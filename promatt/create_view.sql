CREATE OR REPLACE VIEW public.loan_risk_features AS
WITH pre_app_txn AS (
    SELECT
        l.loan_id,
        t.transaction_id,
        tt.direction,
        tt.type_code,
        t.transaction_amount
    FROM public.loans l
    JOIN public.accounts a ON a.customer_id = l.customer_id
    JOIN public.transactions t
        ON t.account_id = a.account_id
        AND t.transaction_timestamp >= (l.application_date - INTERVAL '90 days')
        AND t.transaction_timestamp < l.application_date
    JOIN public.transaction_types tt ON tt.transaction_type_id = t.transaction_type_id
    JOIN public.transaction_statuses ts ON ts.transaction_status_id = t.transaction_status_id
    WHERE ts.status_code = 'COMPLETED'
),
txn_agg AS (
    SELECT
        loan_id,
        COUNT(*) AS txn_count_90d,
        COALESCE(SUM(transaction_amount) FILTER (WHERE direction = 'CREDIT'), 0) AS inflow_90d,
        COALESCE(SUM(transaction_amount) FILTER (WHERE direction = 'DEBIT'), 0) AS outflow_90d,
        COALESCE(STDDEV(transaction_amount), 0) AS txn_amount_stddev_90d,
        MAX(CASE WHEN type_code = 'SALARY' THEN 1 ELSE 0 END) AS has_salary_deposit_90d,
        COUNT(DISTINCT type_code) AS distinct_txn_types_90d
    FROM pre_app_txn
    GROUP BY loan_id
)
SELECT
    l.loan_id,
    l.customer_id,
    l.application_date,
    l.principal_amount,
    l.interest_rate,
    l.term_months,
    lp.loan_type,
    lp.product_name,
    g.gender_name,
    DATE_PART('year', AGE(l.application_date, c.date_of_birth)) AS age_at_application,
    (l.application_date - c.registration_date) AS customer_tenure_days,
    es.status_name AS employment_status,
    ind.industry_name,
    ce.annual_income,
    ROUND(l.principal_amount / NULLIF(ce.annual_income, 0), 4) AS loan_to_income_ratio,
    COALESCE(ta.txn_count_90d, 0) AS txn_count_90d,
    COALESCE(ta.inflow_90d, 0) AS inflow_90d,
    COALESCE(ta.outflow_90d, 0) AS outflow_90d,
    COALESCE(ta.inflow_90d, 0) - COALESCE(ta.outflow_90d, 0) AS net_cashflow_90d,
    ROUND(COALESCE(ta.outflow_90d, 0) / NULLIF(ta.inflow_90d, 0), 4) AS outflow_to_inflow_ratio_90d,
    COALESCE(ta.txn_amount_stddev_90d, 0) AS txn_amount_stddev_90d,
    COALESCE(ta.has_salary_deposit_90d, 0) AS has_salary_deposit_90d,
    COALESCE(ta.distinct_txn_types_90d, 0) AS distinct_txn_types_90d,
    lt.had_late_payment,
    lt.payments_count
FROM public.loans l
JOIN public.customers c ON c.customer_id = l.customer_id
JOIN public.genders g ON g.gender_id = c.gender_id
JOIN public.loan_products lp ON lp.loan_product_id = l.loan_product_id
LEFT JOIN public.customer_employment ce
    ON ce.customer_id = l.customer_id
    AND ce.valid_from <= l.application_date
    AND (ce.valid_to IS NULL OR ce.valid_to >= l.application_date)
LEFT JOIN public.employment_statuses es ON es.employment_status_id = ce.employment_status_id
LEFT JOIN public.industries ind ON ind.industry_id = ce.industry_id
LEFT JOIN txn_agg ta ON ta.loan_id = l.loan_id
JOIN (
    SELECT
        lp2.loan_id,
        MAX(CASE WHEN lps.status_code = 'LATE' THEN 1 ELSE 0 END) AS had_late_payment,
        COUNT(*) AS payments_count
    FROM public.loan_payments lp2
    JOIN public.loan_payment_statuses lps ON lps.payment_status_id = lp2.payment_status_id
    GROUP BY lp2.loan_id
) lt ON lt.loan_id = l.loan_id;

COMMENT ON VIEW public.loan_risk_features IS
'Cash-flow-андеррайтинг: демографические + поведенческие (реальные транзакции за 90 дней до заявки) признаки + таргет had_late_payment (была ли хотя бы одна просрочка LATE по кредиту). Только кредиты, по которым уже есть история платежей.';
