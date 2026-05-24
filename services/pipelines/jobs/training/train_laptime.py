"""
Layer 1 training job — lap-time XGBoost model.

Predicts individual lap time in milliseconds from driver/circuit/tire/weather features.
~120-150k training samples. Expected MAPE: 0.3-0.5%.

Promotion happens INSIDE the training_run context (atomicity guarantee).
"""

from __future__ import annotations

import time
import uuid
from io import BytesIO

import joblib
import numpy as np
import xgboost as xgb
from loguru import logger

from jobs.base import training_run
from jobs.training.evaluation import (
    compute_metrics,
    compute_segment_metrics,
    run_sanity_checks_laptime,
)
from jobs.training.feature_engineering import (
    NAN_SENTINEL,
    build_laptime_features,
    get_laptime_feature_cols,
)
from sklearn.metrics import r2_score
from jobs.training.promotion import save_and_maybe_promote, should_promote
from jobs.training.splits import variant_c_split, walk_forward_folds

MODEL_NAME = "laptime"

HYPERPARAMS = {
    "n_estimators": 500,
    "max_depth": 5,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "reg_alpha": 0.1,
    "reg_lambda": 2.0,
    "early_stopping_rounds": 30,
    "random_state": 42,
    "n_jobs": -1,
}


async def run(pool, *, walk_forward: bool = False) -> dict:
    run_id = f"train_laptime_{uuid.uuid4().hex[:8]}"

    async with training_run(pool, "train_laptime", run_id) as ctx:
        df = await build_laptime_features(pool)
        feature_cols = get_laptime_feature_cols(df)

        # Residual target: predict deviation from circuit baseline.
        # Session C predict endpoint must reconstruct absolute = residual + baseline.
        baseline = df["circuit_median_lap_dry_ms"].copy()
        fallback1 = df["field_median_lap_this_season_ms"]
        fallback2 = df["circuit_fastest_lap_ms"]
        mask1 = baseline == NAN_SENTINEL
        baseline[mask1] = fallback1[mask1]
        mask2 = baseline == NAN_SENTINEL
        baseline[mask2] = fallback2[mask2]
        still_sentinel = baseline == NAN_SENTINEL
        if still_sentinel.any():
            global_median = baseline[~still_sentinel].median()
            baseline[still_sentinel] = global_median
            logger.warning(
                f"baseline: {still_sentinel.sum()} rows used global median fallback "
                f"({global_median:.0f}ms)"
            )
        df["_baseline_ms"] = baseline

        X_all = df[feature_cols].values.astype(np.float32)
        y_abs_all = df["target"].values.astype(np.float32)
        baseline_all = df["_baseline_ms"].values.astype(np.float32)
        y_residual_all = y_abs_all - baseline_all

        train_df, val_df, test_df = variant_c_split(df)
        logger.info(
            f"split: train={len(train_df)} val={len(val_df)} test={len(test_df)}"
        )

        train_idx = train_df.index
        val_idx = val_df.index
        test_idx = test_df.index

        X_train, y_train = X_all[train_idx], y_residual_all[train_idx]
        X_val, y_val = X_all[val_idx], y_residual_all[val_idx]
        X_test = X_all[test_idx]
        y_test_abs = y_abs_all[test_idx]
        baseline_test = baseline_all[test_idx]

        if len(X_val) == 0:
            X_val, y_val = X_test, y_residual_all[test_idx]

        model = xgb.XGBRegressor(**HYPERPARAMS)
        model.fit(
            X_train,
            y_train,
            eval_set=[(X_val, y_val)],
            verbose=False,
        )
        best_iter = getattr(model, "best_iteration", HYPERPARAMS["n_estimators"])
        logger.info(f"training complete, best iteration: {best_iter}")

        if len(X_test) > 0:
            y_pred_residual = model.predict(X_test)
            y_pred = y_pred_residual + baseline_test
            metrics = compute_metrics(y_test_abs, y_pred)
            metrics["residual_r2"] = float(
                r2_score(y_residual_all[test_idx], y_pred_residual)
            )
            logger.info(
                f"absolute: R²={metrics['r2']:.4f} MAE={metrics['mae_ms']:.0f}ms | "
                f"residual R²={metrics['residual_r2']:.4f}"
            )
        else:
            y_pred_train_r = model.predict(X_train)
            y_pred_train = y_pred_train_r + baseline_all[train_idx]
            metrics = compute_metrics(y_abs_all[train_idx], y_pred_train)
            metrics["note"] = "evaluated on train (no test data)"

        metrics["training_set_size"] = int(len(X_train))
        metrics["validation_set_size"] = int(len(X_val))
        metrics["test_set_size"] = int(len(X_test))
        metrics["feature_count"] = int(len(feature_cols))
        metrics["target_type"] = "residual"

        if len(X_test) > 0:
            is_dry_col = feature_cols.index("is_dry") if "is_dry" in feature_cols else None
            if is_dry_col is not None:
                dry_mask = X_test[:, is_dry_col] == 1.0
                wet_mask = ~dry_mask
                metrics.update(compute_segment_metrics(y_test_abs, y_pred, dry_mask, "dry"))
                metrics.update(compute_segment_metrics(y_test_abs, y_pred, wet_mask, "wet"))

            season_col = feature_cols.index("season") if "season" in feature_cols else None
            if season_col is not None:
                recent_mask = X_test[:, season_col] >= 2025
                metrics.update(
                    compute_segment_metrics(y_test_abs, y_pred, recent_mask, "recent_season")
                )

        sanity = run_sanity_checks_laptime(model, feature_cols, residual_model=True)
        metrics["sanity_checks_passed"] = sanity.passed
        metrics["sanity_reason"] = sanity.reason
        logger.info(f"sanity checks: {'PASSED' if sanity.passed else 'FAILED'} — {sanity.reason}")

        if walk_forward:
            folds = walk_forward_folds(df)
            fold_mapes = []
            for i, (fold_train, fold_test) in enumerate(folds):
                ft_cols = get_laptime_feature_cols(fold_train)
                common_cols = [c for c in ft_cols if c in fold_test.columns]
                X_ft = fold_train[common_cols].values.astype(np.float32)
                y_ft_residual = (
                    fold_train["target"].values - fold_train["_baseline_ms"].values
                ).astype(np.float32)
                X_ftest = fold_test[common_cols].values.astype(np.float32)
                y_ftest_abs = fold_test["target"].values.astype(np.float32)
                baseline_ftest = fold_test["_baseline_ms"].values.astype(np.float32)

                fold_model = xgb.XGBRegressor(**HYPERPARAMS)
                fold_model.fit(X_ft, y_ft_residual, verbose=False)
                fold_pred_residual = fold_model.predict(X_ftest)
                fold_pred = fold_pred_residual + baseline_ftest
                fold_m = compute_metrics(y_ftest_abs, fold_pred)
                fold_mapes.append(fold_m["mape"])
                logger.info(f"walk-forward fold {i}: MAPE={fold_m['mape']:.5f}")

            metrics["walk_forward_mape"] = float(np.mean(fold_mapes))
            metrics["walk_forward_folds"] = len(fold_mapes)

        decision = await should_promote(MODEL_NAME, metrics, pool)
        logger.info(f"promotion decision: {decision.promote} — {decision.reason}")

        version = f"v{int(time.time())}"
        buf = BytesIO()
        joblib.dump(model, buf)
        model_bytes = buf.getvalue()

        await save_and_maybe_promote(
            pool=pool,
            model_name=MODEL_NAME,
            version=version,
            model_bytes=model_bytes,
            metrics=metrics,
            feature_schema=feature_cols,
            hyperparameters=HYPERPARAMS,
            promote=decision.promote,
            notes=f"train={len(train_df)} test={len(test_df)} "
                  f"MAE={metrics['mae_ms']:.0f}ms MAPE={metrics['mape']:.5f} "
                  f"reason={decision.reason}",
        )

        ctx.metrics = metrics
        ctx.output_version = version
        ctx.promoted = decision.promote

        return {
            "version": version,
            "promoted": decision.promote,
            "metrics": metrics,
            "reason": decision.reason,
        }
