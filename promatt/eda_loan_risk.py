import psycopg2
import pandas as pd
import numpy as np
import seaborn as sns
import matplotlib.pyplot as plt
import os

sns.set_theme(style="whitegrid")
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

conn = psycopg2.connect(host="localhost", dbname="banking", user="postgres", password="123")
df = pd.read_sql("SELECT * FROM public.loan_risk_features ORDER BY loan_id;", conn)
conn.close()

df.to_csv(os.path.join(OUT_DIR, "loan_risk_features_raw.csv"), index=False)
print(f"Загружено строк: {len(df)}, колонок: {df.shape[1]}")

print("\n=== Пропуски по колонкам ===")
print(df.isna().sum()[df.isna().sum() > 0])

print("\n=== Описательная статистика числовых признаков ===")
print(df.describe().T)

print("\n=== Баланс целевой переменной (had_late_payment) ===")
print(df["had_late_payment"].value_counts(normalize=True))

print("\n=== Доля заявок без видимой банковской истории (txn_count_90d == 0) ===")
print((df["txn_count_90d"] == 0).mean())

print(f"\nЗаявителей с annual_income = 0 (даёт NaN в ratio): "
      f"{(df['annual_income'] == 0).sum()}")

n_before = len(df)
df = df[df["age_at_application"] >= 18].copy()
print(f"Удалено записей с возрастом <18 на момент заявки: {n_before - len(df)}")

df["has_pre_app_history"] = (df["txn_count_90d"] > 0).astype(int)

valid_ratio = df["loan_to_income_ratio"].dropna()
q1, q3 = valid_ratio.quantile([0.25, 0.75])
iqr = q3 - q1
upper_fence = q3 + 1.5 * iqr
n_outliers = (df["loan_to_income_ratio"] > upper_fence).sum()
print(f"\nВыбросов в loan_to_income_ratio (> {upper_fence:.3f} по IQR): {n_outliers}")
df["loan_to_income_ratio_capped"] = df["loan_to_income_ratio"].clip(upper=upper_fence)

print(f"\nВозраст на момент заявки: min={df['age_at_application'].min()}, "
      f"max={df['age_at_application'].max()}")
bad_age = df[(df["age_at_application"] < 18) | (df["age_at_application"] > 90)]
print(f"Некорректных возрастов (<18 или >90): {len(bad_age)}")

df["outflow_ratio_missing"] = df["outflow_to_inflow_ratio_90d"].isna().astype(int)

df.to_csv(os.path.join(OUT_DIR, "loan_risk_features_clean.csv"), index=False)
df.to_excel(os.path.join(OUT_DIR, "loan_risk_features_clean.xlsx"), index=False)
print(f"\nОчищенный датасет сохранён: {len(df)} строк, {df.shape[1]} колонок")

plt.figure(figsize=(7, 5))
late_by_history = df.groupby("has_pre_app_history")["had_late_payment"].mean().reset_index()
late_by_history["has_pre_app_history"] = late_by_history["has_pre_app_history"].map(
    {0: "Нет истории (thin file)", 1: "Есть история транзакций"})
sns.barplot(data=late_by_history, x="has_pre_app_history", y="had_late_payment",
            hue="has_pre_app_history", palette="Reds_r", legend=False)
plt.title("Доля просрочек: с историей транзакций vs без (thin file)")
plt.xlabel("")
plt.ylabel("Доля кредитов с просрочкой")
plt.tight_layout()
plt.savefig(os.path.join(OUT_DIR, "1_bar_late_rate_by_history.png"), dpi=120)
plt.close()

plt.figure(figsize=(10, 6))
has_hist = df[df["has_pre_app_history"] == 1]
sns.histplot(has_hist["net_cashflow_90d"], bins=40, color="teal", kde=True)
plt.title("Распределение чистого денежного потока за 90 дней до заявки")
plt.xlabel("Net cash flow, руб.")
plt.ylabel("Количество заявок")
plt.tight_layout()
plt.savefig(os.path.join(OUT_DIR, "2_hist_net_cashflow.png"), dpi=120)
plt.close()

plt.figure(figsize=(10, 6))
plot_df = has_hist.dropna(subset=["loan_to_income_ratio_capped"])
sns.scatterplot(data=plot_df, x="loan_to_income_ratio_capped", y="net_cashflow_90d",
                 hue="had_late_payment", palette={0: "steelblue", 1: "crimson"}, alpha=0.5)
plt.title("Долговая нагрузка vs денежный поток, по факту просрочки")
plt.xlabel("Сумма кредита / годовой доход (capped)")
plt.ylabel("Net cash flow за 90 дней до заявки")
plt.legend(title="Была просрочка")
plt.tight_layout()
plt.savefig(os.path.join(OUT_DIR, "3_scatter_ratio_vs_cashflow.png"), dpi=120)
plt.close()

heatmap_data = pd.crosstab(df["employment_status"], df["has_salary_deposit_90d"])
heatmap_data.columns = ["Нет зарплатных зачислений", "Есть зарплатные зачисления"]
plt.figure(figsize=(8, 6))
sns.heatmap(heatmap_data, annot=True, fmt="d", cmap="YlGnBu")
plt.title("Заявленный статус занятости vs реальные зарплатные зачисления")
plt.xlabel("")
plt.ylabel("Статус занятости (самозаявленный)")
plt.tight_layout()
plt.savefig(os.path.join(OUT_DIR, "4_heatmap_employment_vs_salary.png"), dpi=120)
plt.close()

print("\nВсе 4 графика сохранены.")

numeric_cols = ["age_at_application", "customer_tenure_days", "principal_amount",
                 "interest_rate", "term_months", "annual_income",
                 "loan_to_income_ratio_capped", "net_cashflow_90d",
                 "outflow_to_inflow_ratio_90d", "txn_count_90d",
                 "has_salary_deposit_90d", "distinct_txn_types_90d", "had_late_payment"]
print("\n=== Корреляция с had_late_payment ===")
print(df[numeric_cols].corr()["had_late_payment"].sort_values())
