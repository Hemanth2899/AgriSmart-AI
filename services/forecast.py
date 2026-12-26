import numpy as np


def forecast_next(prices, lags=5, alpha=1.0):
    """
    Predict next-day modal price using Ridge Regression.

    Input:
        prices: Historical modal prices
        lags: Number of previous observations
        alpha: Regularization strength

    Output:
        low, mid, high, direction
    """

    y = np.asarray(prices, dtype=float)

    if y.ndim != 1:
        raise ValueError("Prices must be a one-dimensional list.")

    y = y[np.isfinite(y)]
    y = y[y > 0]

    if len(y) < 3:
        raise ValueError(
            "At least 3 valid historical prices are required."
        )

    if lags < 1 or alpha < 0:
        raise ValueError("Invalid prediction settings.")

    lags = min(lags, len(y) - 1)

    X = np.array([
        y[i:i + lags]
        for i in range(len(y) - lags)
    ])

    target = y[lags:]

    A = np.column_stack([
        X,
        np.ones(len(X))
    ])

    penalty = np.sqrt(alpha) * np.eye(lags + 1)
    penalty[-1, -1] = 0.0

    coefficients = np.linalg.lstsq(
        np.vstack([A, penalty]),
        np.concatenate([
            target,
            np.zeros(lags + 1)
        ]),
        rcond=None
    )[0]

    residuals = target - A @ coefficients

    std_dev = float(np.std(residuals))

    if not np.isfinite(std_dev):
        raise ValueError("Unable to calculate prediction uncertainty.")

    next_input = np.append(y[-lags:], 1.0)

    mid = float(next_input @ coefficients)

    if not np.isfinite(mid):
        raise ValueError("Invalid predicted price.")

    mid = max(0.0, mid)

    low = max(0.0, mid - 1.64 * std_dev)
    high = mid + 1.64 * std_dev

    change = (mid - y[-1]) / y[-1]

    if change > 0.01:
        direction = "up"
    elif change < -0.01:
        direction = "down"
    else:
        direction = "flat"

    return (
        round(low, 2),
        round(mid, 2),
        round(high, 2),
        direction
    )