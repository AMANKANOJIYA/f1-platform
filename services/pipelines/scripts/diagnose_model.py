"""Diagnostic script: train model and analyze why R²=0.24."""

import asyncio
import os
import sys

import asyncpg
import numpy as np
import pandas as pd

sys.path.insert(0, "/app")

from sklearn.metrics import r2_score, mean_absolute_error

from jobs.training.feature_engineering import (
    build_laptime_features,
    get_laptime_feature_cols,
    NAN_SENTINEL,
)
from jobs.training.splits import variant_c_split


async def main():
    dsn = (
        f"postgresql://{os.environ['POSTGRES_USER']}:{os.environ['POSTGRES_PASSWORD']}"
        f"@{os.environ.get('POSTGRES_HOST','localhost')}:5432/{os.environ['POSTGRES_DB']}"
    )
    pool = await asyncpg.create_pool(dsn, min_size=1, max_size=2)

    df = await build_laptime_features(pool)
    feature_cols = get_laptime_feature_cols(df)

    X_all = df[feature_cols].values.astype(np.float32)
    y_all = df["target"].values.astype(np.float32)

    train_df, val_df, test_df = variant_c_split(df)
    train_idx = train_df.index
    val_idx = val_df.index
    test_idx = test_df.index

    X_train, y_train = X_all[train_idx], y_all[train_idx]
    X_val, y_val = X_all[val_idx], y_all[val_idx]
    X_test, y_test = X_all[test_idx], y_all[test_idx]

    print("=" * 70)
    print("SECTION 1: BASELINE COMPARISONS (no model needed)")
    print("=" * 70)

    # Baseline 1: predict mean of training set
    mean_pred = np.full_like(y_test, y_train.mean())
    r2_mean = r2_score(y_test, mean_pred)
    mae_mean = mean_absolute_error(y_test, mean_pred)
    print(f"Baseline (train mean = {y_train.mean():.0f}ms):")
    print(f"  test R² = {r2_mean:.4f}, MAE = {mae_mean:.0f}ms")
    print()

    # Baseline 2: predict circuit_median_lap_dry_ms
    cml_idx = feature_cols.index("circuit_median_lap_dry_ms")
    cml_pred = X_test[:, cml_idx].copy()
    cml_valid = cml_pred != NAN_SENTINEL
    if cml_valid.sum() > 0:
        r2_cml = r2_score(y_test[cml_valid], cml_pred[cml_valid])
        mae_cml = mean_absolute_error(y_test[cml_valid], cml_pred[cml_valid])
        print(f"Baseline (circuit_median_lap_dry_ms as prediction):")
        print(f"  test R² = {r2_cml:.4f}, MAE = {mae_cml:.0f}ms, n={cml_valid.sum()}")
    print()

    # Baseline 3: predict field_median_lap_this_season_ms
    fml_idx = feature_cols.index("field_median_lap_this_season_ms")
    fml_pred = X_test[:, fml_idx].copy()
    fml_valid = fml_pred != NAN_SENTINEL
    if fml_valid.sum() > 0:
        r2_fml = r2_score(y_test[fml_valid], fml_pred[fml_valid])
        mae_fml = mean_absolute_error(y_test[fml_valid], fml_pred[fml_valid])
        print(f"Baseline (field_median_lap_this_season_ms as prediction):")
        print(f"  test R² = {r2_fml:.4f}, MAE = {mae_fml:.0f}ms, n={fml_valid.sum()}")
    print()

    # Baseline 4: circuit_fastest_lap_ms
    cfl_idx = feature_cols.index("circuit_fastest_lap_ms")
    cfl_pred = X_test[:, cfl_idx].copy()
    cfl_valid = cfl_pred != NAN_SENTINEL
    if cfl_valid.sum() > 0:
        r2_cfl = r2_score(y_test[cfl_valid], cfl_pred[cfl_valid])
        mae_cfl = mean_absolute_error(y_test[cfl_valid], cfl_pred[cfl_valid])
        print(f"Baseline (circuit_fastest_lap_ms as prediction):")
        print(f"  test R² = {r2_cfl:.4f}, MAE = {mae_cfl:.0f}ms, n={cfl_valid.sum()}")
    print()

    print("=" * 70)
    print("SECTION 2: TRAIN XGBoost AND EVALUATE")
    print("=" * 70)
    import xgboost as xgb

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

    model = xgb.XGBRegressor(**HYPERPARAMS)
    model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)

    best_iter = getattr(model, "best_iteration", 500)
    print(f"Best iteration: {best_iter}")

    y_pred_train = model.predict(X_train)
    y_pred_val = model.predict(X_val)
    y_pred_test = model.predict(X_test)

    r2_train = r2_score(y_train, y_pred_train)
    r2_val = r2_score(y_val, y_pred_val)
    r2_test = r2_score(y_test, y_pred_test)
    mae_train = mean_absolute_error(y_train, y_pred_train)
    mae_val = mean_absolute_error(y_val, y_pred_val)
    mae_test = mean_absolute_error(y_test, y_pred_test)

    print(f"Train:  R² = {r2_train:.4f}, MAE = {mae_train:.0f}ms (n={len(y_train)})")
    print(f"Val:    R² = {r2_val:.4f}, MAE = {mae_val:.0f}ms (n={len(y_val)})")
    print(f"Test:   R² = {r2_test:.4f}, MAE = {mae_test:.0f}ms (n={len(y_test)})")
    print()

    # Overfitting gap
    print(f"Overfitting gap (train - test R²): {r2_train - r2_test:.4f}")
    print()

    print("=" * 70)
    print("SECTION 3: FEATURE IMPORTANCE")
    print("=" * 70)
    importances = model.feature_importances_
    fi = sorted(zip(feature_cols, importances), key=lambda x: -x[1])
    for feat, imp in fi:
        print(f"  {feat:40s}: {imp:.4f}")
    print()

    print("=" * 70)
    print("SECTION 4: PREDICTION ERROR BY CIRCUIT (test set)")
    print("=" * 70)
    # Get circuit_id from test_df
    test_analysis = test_df[["race_id", "target"]].copy()
    test_analysis["predicted"] = y_pred_test
    test_analysis["error"] = y_pred_test - y_test
    test_analysis["abs_error"] = np.abs(test_analysis["error"])

    # Get circuit_id per race
    async with pool.acquire() as conn:
        circuit_rows = await conn.fetch(
            "SELECT race_id, circuit_id FROM stats.races WHERE season = 2026"
        )
    circuit_map = {r["race_id"]: r["circuit_id"] for r in circuit_rows}
    test_analysis["circuit_id"] = test_analysis["race_id"].map(circuit_map)

    for circuit, grp in test_analysis.groupby("circuit_id"):
        r2_c = r2_score(grp["target"], grp["predicted"])
        mae_c = grp["abs_error"].mean()
        bias = grp["error"].mean()
        print(
            f"  {str(circuit):25s}: R²={r2_c:+.4f}  MAE={mae_c:>7.0f}ms  "
            f"bias={bias:+7.0f}ms  n={len(grp)}"
        )
    print()

    print("=" * 70)
    print("SECTION 5: PREDICTION DISTRIBUTION")
    print("=" * 70)
    print(f"Test actual:    mean={y_test.mean():.0f} std={y_test.std():.0f} "
          f"min={y_test.min():.0f} max={y_test.max():.0f}")
    print(f"Test predicted: mean={y_pred_test.mean():.0f} std={y_pred_test.std():.0f} "
          f"min={y_pred_test.min():.0f} max={y_pred_test.max():.0f}")
    print()

    # Error distribution
    errors = y_pred_test - y_test
    print(f"Error distribution: mean={errors.mean():.0f} std={errors.std():.0f} "
          f"p5={np.percentile(errors,5):.0f} p95={np.percentile(errors,95):.0f}")
    print()

    # Check if model predictions are collapsing to mean
    pred_std_ratio = y_pred_test.std() / y_test.std()
    print(f"Prediction std / actual std ratio: {pred_std_ratio:.4f}")
    print(f"  (1.0 = good, <0.5 = predictions collapsing to mean)")
    print()

    print("=" * 70)
    print("SECTION 6: FIRST LAP vs NORMAL LAP ANALYSIS")
    print("=" * 70)
    first_lap_mask = test_df["is_first_lap"].values == 1.0 if "is_first_lap" in test_df.columns else X_test[:, feature_cols.index("is_first_lap")] == 1.0
    normal_mask = ~first_lap_mask

    if first_lap_mask.sum() > 0:
        r2_first = r2_score(y_test[first_lap_mask], y_pred_test[first_lap_mask]) if first_lap_mask.sum() > 1 else float('nan')
        r2_normal = r2_score(y_test[normal_mask], y_pred_test[normal_mask])
        mae_first = mean_absolute_error(y_test[first_lap_mask], y_pred_test[first_lap_mask])
        mae_normal = mean_absolute_error(y_test[normal_mask], y_pred_test[normal_mask])
        print(f"First laps:  R²={r2_first:.4f}, MAE={mae_first:.0f}ms (n={first_lap_mask.sum()})")
        print(f"Normal laps: R²={r2_normal:.4f}, MAE={mae_normal:.0f}ms (n={normal_mask.sum()})")
    print()

    print("=" * 70)
    print("SECTION 7: WITHOUT early stopping (train longer)")
    print("=" * 70)
    model2 = xgb.XGBRegressor(
        n_estimators=500, max_depth=5, learning_rate=0.05,
        subsample=0.8, colsample_bytree=0.8,
        reg_alpha=0.1, reg_lambda=2.0,
        random_state=42, n_jobs=-1,
    )
    model2.fit(X_train, y_train, verbose=False)
    y_pred2_test = model2.predict(X_test)
    y_pred2_train = model2.predict(X_train)
    r2_2_train = r2_score(y_train, y_pred2_train)
    r2_2_test = r2_score(y_test, y_pred2_test)
    print(f"Full 500 trees (no early stop): train R²={r2_2_train:.4f}, test R²={r2_2_test:.4f}")
    print()

    print("=" * 70)
    print("SECTION 8: SIMPLE LINEAR MODEL AS REFERENCE")
    print("=" * 70)
    from sklearn.linear_model import LinearRegression
    lr = LinearRegression()
    lr.fit(X_train, y_train)
    y_lr_test = lr.predict(X_test)
    y_lr_train = lr.predict(X_train)
    r2_lr_train = r2_score(y_train, y_lr_train)
    r2_lr_test = r2_score(y_test, y_lr_test)
    print(f"Linear regression: train R²={r2_lr_train:.4f}, test R²={r2_lr_test:.4f}")
    print()

    # Print top linear coefficients
    coefs = sorted(zip(feature_cols, lr.coef_), key=lambda x: -abs(x[1]))
    print("Top linear coefficients:")
    for feat, coef in coefs[:10]:
        print(f"  {feat:40s}: {coef:+.6f}")
    print()

    print("=" * 70)
    print("SECTION 9: PER-CIRCUIT R² ON TRAINING DATA")
    print("=" * 70)
    train_analysis = train_df[["race_id", "target"]].copy()
    train_analysis["predicted"] = y_pred_train
    async with pool.acquire() as conn:
        all_circuits = await conn.fetch(
            "SELECT race_id, circuit_id FROM stats.races"
        )
    all_circuit_map = {r["race_id"]: r["circuit_id"] for r in all_circuits}
    train_analysis["circuit_id"] = train_analysis["race_id"].map(all_circuit_map)

    circuit_r2s = []
    for circuit, grp in train_analysis.groupby("circuit_id"):
        if len(grp) > 10:
            r2_c = r2_score(grp["target"], grp["predicted"])
            circuit_r2s.append((circuit, r2_c, len(grp)))

    circuit_r2s.sort(key=lambda x: x[1])
    print("Worst 5 circuits (training R²):")
    for circ, r2_c, n in circuit_r2s[:5]:
        print(f"  {str(circ):25s}: R²={r2_c:.4f}  n={n}")
    print("Best 5 circuits:")
    for circ, r2_c, n in circuit_r2s[-5:]:
        print(f"  {str(circ):25s}: R²={r2_c:.4f}  n={n}")
    print()

    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
