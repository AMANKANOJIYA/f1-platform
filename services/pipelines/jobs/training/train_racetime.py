"""
Layer 2 training job — race-time XGBoost model.

Predicts total race finish time in milliseconds from grid/qualifying/form/circuit features.
~2500 training samples. Expected MAPE: 0.5-2%.

Uses ACTUAL avg_lap_ms from lap_times (ground truth), NOT Layer 1 predictions.
Stacking discipline: train on truth, serve with predictions.
"""

from __future__ import annotations

import time
import uuid
from io import BytesIO

import joblib
import numpy as np
import xgboost as xgb
from loguru import logger
from sklearn.metrics import r2_score

from jobs.base import training_run
from jobs.training.evaluation import (
    compute_metrics,
    compute_segment_metrics,
    run_sanity_checks_racetime,
)
from jobs.training.feature_engineering import (
    NAN_SENTINEL,
    build_racetime_features,
    get_racetime_feature_cols,
)
from jobs.training.promotion import save_and_maybe_promote, should_promote
from jobs.training.splits import variant_c_split, walk_forward_folds

MODEL_NAME = "racetime"

HYPERPARAMS = {
    "n_estimators": 200,
    "max_depth": 3,
    "learning_rate": 0.02,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "reg_alpha": 1.0,
    "reg_lambda": 10.0,
    "early_stopping_rounds": 30,
    "random_state": 42,
    "n_jobs": -1,
}

# Residual training is noisy due to safety car periods in historical data.
# Clip extreme training residuals so the model learns pit-stop/grid-position
# corrections without overfitting to unpredictable safety car deltas.
RESIDUAL_CLIP_MS = 300_000  # ±5 minutes — covers pit stops, excludes safety car outliers


async def run(pool, *, walk_forward: bool = False) -> dict:
    run_id = f"train_racetime_{uuid.uuid4().hex[:8]}"

    async with training_run(pool, "train_racetime", run_id) as ctx:
        df = await build_racetime_features(pool)
        feature_cols = get_racetime_feature_cols()

        # Residual target: predict deviation from simple baseline.
        # baseline = avg_lap_ms × expected_total_laps (per row).
        # NOTE: Predict service must reconstruct absolute race time at inference:
        #   predicted_race_time = model.predict(features) + (avg_lap_ms * expected_total_laps)
        # Session C will wire this up.
        avg_lap = df["avg_lap_ms"].values.astype(np.float64)
        total_laps = df["expected_total_laps"].values.astype(np.float64)

        # Fix sentinel contamination: when either feature is -1 (missing),
        # the baseline becomes garbage. Replace with median of valid baselines.
        sentinel_mask = (avg_lap == NAN_SENTINEL) | (total_laps == NAN_SENTINEL)
        baseline = (avg_lap * total_laps).astype(np.float32)
        if sentinel_mask.any():
            valid_baselines = baseline[~sentinel_mask]
            fallback = float(np.median(valid_baselines)) if len(valid_baselines) > 0 else 5400000.0
            baseline[sentinel_mask] = fallback
            logger.warning(
                f"baseline: {sentinel_mask.sum()} rows had sentinel features, "
                f"used median fallback ({fallback:.0f}ms)"
            )
        df["_baseline_ms"] = baseline

        X_all = df[feature_cols].values.astype(np.float32)
        y_abs_all = df["target"].values.astype(np.float32)
        y_residual_all = y_abs_all - baseline

        # Clip extreme residuals for training only (safety car / red flag noise).
        # Evaluation always uses unclipped absolute reconstruction.
        clipped = np.clip(y_residual_all, -RESIDUAL_CLIP_MS, RESIDUAL_CLIP_MS)
        n_clipped = int((clipped != y_residual_all).sum())
        if n_clipped > 0:
            logger.info(
                f"residual clipping: {n_clipped} rows clipped to "
                f"±{RESIDUAL_CLIP_MS/1000:.0f}s"
            )
        y_residual_clipped = clipped

        train_df, val_df, test_df = variant_c_split(df)
        logger.info(
            f"split: train={len(train_df)} val={len(val_df)} test={len(test_df)}"
        )

        train_idx = train_df.index
        val_idx = val_df.index
        test_idx = test_df.index

        X_train, y_train = X_all[train_idx], y_residual_clipped[train_idx]
        X_val, y_val = X_all[val_idx], y_residual_clipped[val_idx]
        X_test = X_all[test_idx]
        y_test_abs = y_abs_all[test_idx]
        baseline_test = baseline[test_idx]

        if len(X_val) == 0:
            X_val, y_val = X_test, y_residual_clipped[test_idx]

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
            metrics["residual_mae_ms"] = float(
                np.mean(np.abs(y_residual_all[test_idx] - y_pred_residual))
            )
            # Baseline-only R² for comparison (model should beat this)
            metrics["baseline_only_r2"] = float(
                r2_score(y_test_abs, baseline_test)
            )
            metrics["baseline_only_mae_ms"] = float(
                np.mean(np.abs(y_test_abs - baseline_test))
            )
            logger.info(
                f"absolute: R²={metrics['r2']:.4f} MAE={metrics['mae_ms']:.0f}ms "
                f"MAPE={metrics['mape']:.5f} | "
                f"residual R²={metrics['residual_r2']:.4f} "
                f"residual MAE={metrics['residual_mae_ms']:.0f}ms | "
                f"baseline-only R²={metrics['baseline_only_r2']:.4f} "
                f"MAE={metrics['baseline_only_mae_ms']:.0f}ms"
            )
        else:
            y_pred_train_r = model.predict(X_train)
            y_pred_train = y_pred_train_r + baseline[train_idx]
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

        sanity = run_sanity_checks_racetime(model, feature_cols, residual_model=True)
        metrics["sanity_checks_passed"] = sanity.passed
        metrics["sanity_reason"] = sanity.reason
        logger.info(f"sanity checks: {'PASSED' if sanity.passed else 'FAILED'} — {sanity.reason}")

        # Feature importance (top 5)
        if hasattr(model, "feature_importances_"):
            importances = model.feature_importances_
            top_indices = np.argsort(importances)[::-1][:5]
            top_features = [(feature_cols[i], float(importances[i])) for i in top_indices]
            metrics["top_5_features"] = top_features
            for fname, fval in top_features:
                logger.info(f"  feature importance: {fname} = {fval:.4f}")

        if walk_forward:
            folds = walk_forward_folds(df)
            fold_mapes = []
            for i, (fold_train, fold_test) in enumerate(folds):
                X_ft = fold_train[feature_cols].values.astype(np.float32)
                baseline_ft = fold_train["_baseline_ms"].values.astype(np.float32)
                y_ft_residual = (
                    fold_train["target"].values - baseline_ft
                ).astype(np.float32)
                X_ftest = fold_test[feature_cols].values.astype(np.float32)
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

        # Hard gate: never promote if absolute R² < 0.70
        if decision.promote and metrics.get("r2", 0) < 0.70:
            decision.promote = False
            decision.reason = (
                f"blocked: absolute R²={metrics['r2']:.4f} < 0.70 threshold "
                f"(original: {decision.reason})"
            )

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
