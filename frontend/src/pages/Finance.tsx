import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CalendarDays, BookOpen, ClipboardList, BookMarked, Scale, ArrowRight, Wallet, Landmark, TrendingUp, ReceiptText } from 'lucide-react';
import { RoleGuard } from '../components/RoleGuard';
import { financeService } from '../services/financeService';
import { useAuth } from '../context/AuthContext';
import { getApiErrorMessage } from '../utils/errors';

const sections = [
  { title: 'Financial Years', description: 'Manage reporting periods and year status.', path: '/finance/years', icon: CalendarDays, accent: '#60a5fa' },
  { title: 'Chart of Accounts', description: 'Review the accounts used by your organization.', path: '/finance/accounts', icon: BookOpen, accent: '#a78bfa' },
  { title: 'Journal Entries', description: 'Record and review balanced journal entries.', path: '/finance/journals', icon: ClipboardList, accent: '#4ade80' },
  { title: 'Guided Vouchers', description: 'Record receipts, payments and cash/bank transfers.', path: '/finance/vouchers', icon: ClipboardList, accent: '#22d3ee' },
  { title: 'General Ledger', description: 'Review activity and balances by account.', path: '/finance/general-ledger', icon: BookMarked, accent: '#fbbf24' },
  { title: 'Trial Balance', description: 'Compare account debit and credit balances.', path: '/finance/trial-balance', icon: Scale, accent: '#fb7185' },
];

export default function Finance() {
  const { user } = useAuth();
  const canWrite = ['Super Admin', 'FPO Admin', 'Accountant'].includes(user?.role?.name || '');
  const [status, setStatus] = useState<any>(null);
  const [years, setYears] = useState<any[]>([]);
  const [financialYearId, setFinancialYearId] = useState('');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [summary, setSummary] = useState<any>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    financeService.setupStatus().then(r => setStatus(r.data))
      .catch(e => setError(getApiErrorMessage(e, 'Unable to load Finance')));
    financeService.years().then(r => {
      setYears(r.data);
      const current = r.data.find((year: any) => year.is_current);
      if (current) setFinancialYearId(String(current.id));
    }).catch(e => setError(getApiErrorMessage(e, 'Unable to load financial years')));
  }, []);

  useEffect(() => {
    if (!financialYearId) return;
    financeService.financialDashboard({
      financial_year_id: Number(financialYearId),
      ...(fromDate ? { start_date: fromDate } : {}),
      ...(toDate ? { end_date: toDate } : {}),
    }).then(r => { setSummary(r.data); setError(''); })
      .catch(e => { setSummary(null); setError(getApiErrorMessage(e, 'Unable to load financial dashboard')); });
  }, [financialYearId, fromDate, toDate]);

  const setup = async () => {
    setError('');
    try {
      await financeService.setup();
      const response = await financeService.setupStatus();
      setStatus(response.data);
    } catch (e) {
      setError(getApiErrorMessage(e, 'Unable to set up accounts'));
    }
  };

  return <RoleGuard allowedRoles={['Super Admin', 'FPO Admin', 'Accountant', 'Manager', 'Viewer']}>
    <div className="page-wrapper">
      <header className="page-header">
        <div><h2 className="page-title">Finance</h2><p className="page-subtitle">Accounting foundation and financial reports</p></div>
      </header>
      <section className="stat-card" style={{ padding: 16, marginBottom: 18 }}>
        <div className="form-grid">
          <label className="form-group"><span className="form-label">Financial year</span><select className="form-select" value={financialYearId} onChange={e => setFinancialYearId(e.target.value)}><option value="">Select financial year</option>{years.map(year => <option key={year.id} value={year.id}>{year.name}</option>)}</select></label>
          <label className="form-group"><span className="form-label">From date (optional)</span><input className="form-input" type="date" value={fromDate} onChange={e => setFromDate(e.target.value)} /></label>
          <label className="form-group"><span className="form-label">To date (optional)</span><input className="form-input" type="date" value={toDate} onChange={e => setToDate(e.target.value)} /></label>
        </div>
      </section>
      {summary && <section style={{ marginBottom: 22 }}>
        <h3 className="section-title">Posted journal summary through {summary.end_date}</h3>
        <div className="cards-grid">
          {([
            ['Income', summary.income, TrendingUp], ['Expenditure', summary.expenditure, ReceiptText],
            ['Surplus / deficit', summary.surplus_deficit, Scale],
            ['Cash in hand', summary.cash_balance, Wallet], ['Bank', summary.bank_balance, Landmark],
            ['Customer receivables', summary.receivables, BookOpen], ['Farmer payables', summary.payables, ClipboardList],
          ] as const).map(([label, value, Icon]) => <div className="stat-card" key={label}>
            <div className="stat-card-header"><Icon size={20} /><span className="stat-label">{label}</span></div>
            <div className="stat-value">INR {Number(value || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}</div>
          </div>)}
        </div>
        <div className="form-grid" style={{ marginTop: 16 }}>
          <div className="stat-card" style={{ padding: 16 }}>
            <h3 className="section-title">Bank balances by account</h3>
            {summary.bank_accounts.length ? summary.bank_accounts.map((account: any) => <div key={account.account_id} className="flex justify-between py-2 border-b border-gray-700"><span>{account.account_name}</span><span>INR {Number(account.balance).toLocaleString('en-IN', { maximumFractionDigits: 2 })}</span></div>) : <p className="text-muted">No bank accounts configured.</p>}
          </div>
          <div className="stat-card" style={{ padding: 16 }}>
            <h3 className="section-title">Monthly income and expenditure</h3>
            {summary.monthly.map((month: any) => <div key={month.month} className="flex justify-between py-2 border-b border-gray-700"><span>{month.month}</span><span>INR {Number(month.income).toLocaleString('en-IN')} / INR {Number(month.expenditure).toLocaleString('en-IN')}</span></div>)}
          </div>
        </div>
        <div className="stat-card" style={{ padding: 16, marginTop: 16 }}>
          <h3 className="section-title">Recent posted transactions</h3>
          {summary.recent_transactions.length ? summary.recent_transactions.map((entry: any) => <div key={entry.journal_id} className="flex justify-between py-2 border-b border-gray-700"><span>{entry.journal_no} - {entry.narration}</span><span>{entry.date} - {entry.voucher_type}</span></div>) : <p className="text-muted">No posted transactions in this period.</p>}
        </div>
        <div className="form-grid" style={{ marginTop: 16 }}>
          <div className="stat-card" style={{ padding: 16 }}>
            <h3 className="section-title">Income and expenditure by account</h3>
            {summary.income_expenditure_accounts.length ? summary.income_expenditure_accounts.map((account: any) => <div key={account.account_id} className="flex justify-between py-2 border-b border-gray-700"><span>{account.account_code} - {account.account_name}</span><span>INR {Number(account.amount).toLocaleString('en-IN', { maximumFractionDigits: 2 })}</span></div>) : <p className="text-muted">No income or expenditure posted in this period.</p>}
          </div>
          <div className="stat-card" style={{ padding: 16 }}>
            <h3 className="section-title">Party outstanding balances</h3>
            {summary.party_outstanding_items.length ? summary.party_outstanding_items.map((party: any) => <div key={`${party.party_type}-${party.party_id}-${party.account_type}`} className="flex justify-between py-2 border-b border-gray-700"><span>{party.party_name} - {party.account_type}</span><span>INR {Number(party.balance).toLocaleString('en-IN', { maximumFractionDigits: 2 })}</span></div>) : <p className="text-muted">No posted customer or farmer balances by {summary.as_on_date}.</p>}
          </div>
        </div>
      </section>}
      {error && <div className="error-banner" style={{ marginBottom: 18 }}>{error}</div>}
      <div className="cards-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 210px), 1fr))', gap: 14, marginBottom: 24 }}>
        {sections.map(({ title, description, path, icon: Icon, accent }) => <Link
          className="stat-card"
          key={path}
          to={path}
          style={{ display: 'flex', flexDirection: 'column', minHeight: 152, textDecoration: 'none', color: 'inherit', gap: 12 }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ width: 38, height: 38, display: 'grid', placeItems: 'center', borderRadius: 9, background: `${accent}18`, color: accent }}><Icon size={19} /></span>
            <ArrowRight size={16} style={{ color: 'var(--text-muted)' }} />
          </div>
          <div>
            <h3 style={{ fontSize: '0.98rem', color: 'var(--text-primary)', marginBottom: 5 }}>{title}</h3>
            <p style={{ fontSize: '0.78rem', lineHeight: 1.5, color: 'var(--text-secondary)' }}>{description}</p>
          </div>
        </Link>)}
      </div>
      {canWrite && status && !status.configured && <section className="stat-card" style={{ padding: '18px 20px' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 16, flexWrap: 'wrap' }}>
          <div><h3 style={{ fontSize: '0.95rem', marginBottom: 5 }}>Finance setup</h3><p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem' }}>Install the default 23 account chart for this organization.</p></div>
          <button className="btn btn-primary" onClick={setup}>Set up chart of accounts</button>
        </div>
      </section>}
    </div>
  </RoleGuard>;
}
