import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, ArrowLeftRight, CircleDollarSign, Wallet } from 'lucide-react';
import { RoleGuard } from '../components/RoleGuard';
import { PaymentForm } from '../components/PaymentForm';
import { financeService, FinanceAccount, FinanceYear } from '../services/financeService';
import { farmerService } from '../services/farmerService';
import { customerService } from '../services/salesService';
import { getApiErrorMessage } from '../utils/errors';

type VoucherType = 'RECEIPT' | 'PAYMENT' | 'CONTRA';

export default function FinanceVouchers() {
  const navigate = useNavigate();
  const keyRef = useRef<string | null>(null);
  const [type, setType] = useState<VoucherType>('RECEIPT');
  const [accounts, setAccounts] = useState<FinanceAccount[]>([]);
  const [years, setYears] = useState<FinanceYear[]>([]);
  const [farmers, setFarmers] = useState<any[]>([]);
  const [customers, setCustomers] = useState<any[]>([]);
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [year, setYear] = useState('');
  const [amount, setAmount] = useState('');
  const [cashBank, setCashBank] = useState('');
  const [source, setSource] = useState('');
  const [destination, setDestination] = useState('');
  const [counter, setCounter] = useState('');
  const [partyId, setPartyId] = useState('');
  const [method, setMethod] = useState('Bank Transfer');
  const [reference, setReference] = useState('');
  const [narration, setNarration] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [procurementPaymentMode, setProcurementPaymentMode] = useState(false);

  useEffect(() => {
    Promise.all([financeService.accounts(), financeService.years(), farmerService.getFarmers(), customerService.getActiveCustomers()])
      .then(([a, y, f, c]) => {
        setAccounts(a.data.filter(item => item.is_active));
        setYears(y.data);
        setFarmers(f.data.filter((item: any) => item.is_active));
        setCustomers(c.data.filter((item: any) => item.is_active));
        const current = y.data.find(item => item.is_current);
        if (current) setYear(String(current.id));
      })
      .catch(e => setError(getApiErrorMessage(e, 'Unable to load voucher options')));
  }, []);

  const cashAccounts = accounts.filter(account => account.account_type === 'Asset' && ['CASH', 'BANK'].includes(account.account_subtype || ''));
  const counterAccount = accounts.find(account => account.id === Number(counter));
  const partyType = counterAccount?.system_key === 'ACCOUNTS_RECEIVABLE' ? 'CUSTOMER' : counterAccount?.system_key === 'ACCOUNTS_PAYABLE_FARMERS' ? 'FARMER' : null;
  const parties = partyType === 'CUSTOMER' ? customers : farmers;
  const cashBankLabel = useMemo(() => type === 'RECEIPT' ? 'Deposit to' : 'Pay from', [type]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault(); setError(''); setSuccess(''); setBusy(true);
    try {
      keyRef.current ??= crypto.randomUUID();
      const payload: Record<string, unknown> = {
        voucher_type: type, entry_date: date, financial_year_id: Number(year), amount,
        payment_method: method, reference_number: reference || null, narration: narration.trim(),
        party_type: partyType, party_id: partyType && partyId ? Number(partyId) : null,
      };
      if (type === 'CONTRA') {
        payload.source_account_id = Number(source);
        payload.destination_account_id = Number(destination);
      } else {
        payload.cash_bank_account_id = Number(cashBank);
        payload.counter_account_id = Number(counter);
      }
      const result = await financeService.createVoucher(payload, keyRef.current);
      keyRef.current = null;
      setSuccess(`Voucher ${result.data.journal_no} posted.`);
      setAmount(''); setReference(''); setNarration(''); setPartyId('');
    } catch (e) {
      setError(getApiErrorMessage(e, 'Unable to post voucher'));
    } finally { setBusy(false); }
  };

  const submitProcurementPayment = async (payment: Record<string, unknown>) => {
    setError(''); setSuccess(''); setBusy(true);
    try {
      keyRef.current ??= crypto.randomUUID();
      const result = await financeService.createProcurementPayment(payment, keyRef.current);
      keyRef.current = null;
      setSuccess(result.data.journal_entry_id
        ? `Payment ${result.data.payment_no} recorded and posted.`
        : `Payment ${result.data.payment_no} recorded as pending.`);
      setProcurementPaymentMode(false);
    } catch (e) {
      setError(getApiErrorMessage(e, 'Unable to record procurement payment'));
    } finally { setBusy(false); }
  };

  return <RoleGuard allowedRoles={['Super Admin', 'FPO Admin', 'Accountant']}>
    <div className="page-wrapper">
      <header className="page-header">
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 14 }}>
          <button type="button" className="btn btn-ghost" onClick={() => navigate('/finance')}><ArrowLeft size={15} />Back to Finance</button>
          <div><h2 className="page-title">Financial Vouchers</h2><p className="page-subtitle">Record receipts, payments and cash/bank transfers.</p></div>
        </div>
        <Link className="btn btn-ghost" to="/payments">Payment history</Link>
      </header>
      {error && <div className="error-banner" role="alert">{error}</div>}
      {success && <div className="success-banner" role="status">{success}</div>}
      <section className="stat-card" style={{ padding: 20 }}>
        <div className="form-grid" style={{ marginBottom: 16 }}>
          <button type="button" className={`btn ${procurementPaymentMode ? 'btn-primary' : 'btn-ghost'}`} onClick={() => { setProcurementPaymentMode(true); keyRef.current = null; }}>
            Farmer / Procurement Payment
          </button>
          <button type="button" className={`btn ${!procurementPaymentMode ? 'btn-primary' : 'btn-ghost'}`} onClick={() => { setProcurementPaymentMode(false); keyRef.current = null; }}>
            General Vouchers
          </button>
        </div>
        {!procurementPaymentMode ? <>
        <div className="form-grid" style={{ marginBottom: 16 }}>
          {(['RECEIPT', 'PAYMENT', 'CONTRA'] as VoucherType[]).map((item) => <button key={item} type="button" className={`btn ${type === item ? 'btn-primary' : 'btn-ghost'}`} onClick={() => { setType(item); setPartyId(''); keyRef.current = null; }}>
            {item === 'RECEIPT' ? <CircleDollarSign size={16} /> : item === 'PAYMENT' ? <Wallet size={16} /> : <ArrowLeftRight size={16} />}{item === 'CONTRA' ? 'Contra Voucher' : `${item[0]}${item.slice(1).toLowerCase()} Voucher`}
          </button>)}
        </div>
        <form onSubmit={submit} className="form-grid">
          <label className="form-group"><span className="form-label">Date</span><input className="form-input" type="date" required value={date} onChange={e => setDate(e.target.value)} /></label>
          <label className="form-group"><span className="form-label">Financial year</span><select className="form-select" required value={year} onChange={e => setYear(e.target.value)}><option value="">Select financial year</option>{years.map(item => <option key={item.id} value={item.id}>{item.name}{item.is_locked ? ' (Locked)' : ''}</option>)}</select></label>
          {type !== 'CONTRA' && <>
            <label className="form-group"><span className="form-label">{cashBankLabel}</span><select className="form-select" required value={cashBank} onChange={e => setCashBank(e.target.value)}><option value="">Select cash/bank account</option>{cashAccounts.map(item => <option key={item.id} value={item.id}>{item.account_name}</option>)}</select></label>
            <label className="form-group"><span className="form-label">{type === 'RECEIPT' ? 'Received under / party account' : 'Expense or payable account'}</span><select className="form-select" required value={counter} onChange={e => { setCounter(e.target.value); setPartyId(''); }}><option value="">Select account</option>{accounts.filter(item => item.id !== Number(cashBank) && !(type === 'PAYMENT' && item.system_key === 'ACCOUNTS_PAYABLE_FARMERS')).map(item => <option key={item.id} value={item.id}>{item.account_code} - {item.account_name}</option>)}</select></label>
            {partyType && <label className="form-group"><span className="form-label">{partyType === 'CUSTOMER' ? 'Customer' : 'Farmer'}</span><select className="form-select" required value={partyId} onChange={e => setPartyId(e.target.value)}><option value="">Select {partyType.toLowerCase()}</option>{parties.map((item: any) => <option key={item.id} value={item.id}>{item.customer_name || item.farmer_name}</option>)}</select></label>}
          </>}
          {type === 'CONTRA' && <>
            <label className="form-group"><span className="form-label">Transfer from</span><select className="form-select" required value={source} onChange={e => setSource(e.target.value)}><option value="">Select source account</option>{cashAccounts.map(item => <option key={item.id} value={item.id}>{item.account_name}</option>)}</select></label>
            <label className="form-group"><span className="form-label">Transfer to</span><select className="form-select" required value={destination} onChange={e => setDestination(e.target.value)}><option value="">Select destination account</option>{cashAccounts.filter(item => item.id !== Number(source)).map(item => <option key={item.id} value={item.id}>{item.account_name}</option>)}</select></label>
          </>}
          <label className="form-group"><span className="form-label">Amount</span><input className="form-input" type="number" min="0.01" step="0.01" required value={amount} onChange={e => setAmount(e.target.value)} /></label>
          <label className="form-group"><span className="form-label">Payment method</span><select className="form-select" value={method} onChange={e => setMethod(e.target.value)}><option>Bank Transfer</option><option>Cash</option><option>UPI</option><option>Cheque</option><option>Other</option></select></label>
          <label className="form-group"><span className="form-label">Reference</span><input className="form-input" maxLength={100} value={reference} onChange={e => setReference(e.target.value)} /></label>
          <label className="form-group" style={{ gridColumn: '1 / -1' }}><span className="form-label">Narration</span><textarea className="form-textarea" required maxLength={1000} value={narration} onChange={e => setNarration(e.target.value)} /></label>
          <div style={{ gridColumn: '1 / -1', display: 'flex', justifyContent: 'flex-end' }}><button className="btn btn-primary" type="submit" disabled={busy || !year}>{busy ? 'Posting…' : `Post ${type.toLowerCase()} voucher`}</button></div>
        </form>
        </> : <PaymentForm submitting={busy} onSubmit={submitProcurementPayment} onCancel={() => setProcurementPaymentMode(false)} />}
      </section>
    </div>
  </RoleGuard>;
}
