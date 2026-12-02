"""Feature engineering added in V2."""
import pandas as pd


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["age_x_bmi"] = df["age"] * df["bmi"]
    df["s5_squared"] = df["s5"] ** 2
    return df
