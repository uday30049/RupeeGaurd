import pandas as pd
from backend.graph import audit_state
from backend.graph.audit_state import AuditState

from fastapi import HTTPException
import pandas as pd
from backend.graph.audit_state import AuditState

def auditor_node(audit_state: AuditState) -> AuditState:
    audit_state['execution_logs'].append("Audit Node: Starting transaction audit.")
    df = pd.DataFrame(audit_state['raw_transactions'])

    detected_columns = audit_state.get('detected_columns')
    if detected_columns is None:
        detected_columns = {
            'transaction_id': 'TransactionID' in df.columns,
            'date': 'Date' in df.columns,
            'merchant': 'Merchant' in df.columns,
            'amount': 'Amount' in df.columns,
            'status': 'Status' in df.columns,
        }

    flagged = []

    # Only run subscription/price hike/duplicate analyses if merchant and amount exist
    if detected_columns.get('merchant') and detected_columns.get('amount'):
        recurring_merchants = df['Merchant'].value_counts()
        audit_state['execution_logs'].append(f"Recurring merchants: {dict(recurring_merchants)}")

        subs = df[df['Category'] == 'Subscription'] if 'Category' in df.columns else pd.DataFrame()

        for merchant in subs['Merchant'].unique() if not subs.empty else []:
            merchant_subs = subs[subs['Merchant'] == merchant].sort_values('Date')
            amounts = merchant_subs['Amount'].tolist()
            if any(earlier < later for earlier, later in zip(amounts, amounts[1:])):
                flagged.append({
                    'id': f'price_hike_{merchant}',
                    'type': 'Price Hike',
                    'description': f'Price hike detected for {merchant}',
                    'transaction_ids': merchant_subs['TransactionID'].tolist() if 'TransactionID' in df.columns else [],
                    'amount': max(amounts) - min(amounts),
                    'dates': merchant_subs['Date'].tolist() if 'Date' in df.columns else [],
                    'merchant': merchant
                })

        for merchant in subs['Merchant'].unique() if not subs.empty else []:
            merchant_subs = subs[subs['Merchant'] == merchant].sort_values('Date')
            if 'Date' in df.columns:
                dates = pd.to_datetime(merchant_subs['Date'])
                if len(dates) > 1:
                    gaps = dates.diff().dt.days.fillna(0)
                    if any(gaps > 30):
                        flagged.append({
                            'id': f'post_trial_renewal_{merchant}',
                            'type': 'Post-Trial Renewal',
                            'description': f'Post-trial subscription renewal detected for {merchant}',
                            'transaction_ids': merchant_subs['TransactionID'].tolist() if 'TransactionID' in df.columns else [],
                            'amount': merchant_subs['Amount'].max(),
                            'dates': merchant_subs['Date'].tolist(),
                            'merchant': merchant
                        })

        duplicates = []
        if all(col in df.columns for col in ['Merchant', 'Date', 'Amount']):
            for (merchant, date, amount), group in df.groupby(['Merchant', 'Date', 'Amount']):
                if len(group) > 1:
                    duplicates.append({
                        'id': f'duplicate_{merchant}_{date}',
                        'type': 'Duplicate Charge',
                        'description': f'Duplicate charges detected for {merchant} on {date}',
                        'transaction_ids': group['TransactionID'].tolist() if 'TransactionID' in df.columns else [],
                        'amount': amount,
                        'dates': [date],
                        'merchant': merchant
                    })
            flagged.extend(duplicates)
    else:
        audit_state['execution_logs'].append("Skipping subscription, price hike, and duplicate analyses due to missing 'Merchant' or 'Amount' columns.")

    # Fee waiver candidate, requires several columns
    required_fee_cols = ['Category', 'Mode', 'TransactionID', 'Amount', 'Merchant', 'Date']
    if all(col in df.columns for col in required_fee_cols):
        fees = df[(df['Category'] == 'Fees') & (df['Mode'] == 'CreditCard')]
        for _, row in fees.iterrows():
            flagged.append({
                'id': f'fee_waiver_{row.TransactionID}',
                'type': 'Fee Waiver Candidate',
                'description': f'Potential fee waiver candidate for transaction {row.TransactionID}',
                'transaction_ids': [row.TransactionID],
                'amount': row.Amount,
                'dates': [row.Date],
                'merchant': row.Merchant
            })
    else:
        audit_state['execution_logs'].append("Skipping fee waiver candidate analysis due to missing required columns.")

    audit_state['auditor_findings'] = flagged
    audit_state['flagged_anomalies'] = flagged.copy()
    audit_state['execution_logs'].append(f"Audit Node: Flagged {len(flagged)} anomalies.")
    return audit_state
