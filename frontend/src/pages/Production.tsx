import { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { RoleGuard } from '../components/RoleGuard';
import { cropMasterService } from '../services/cropMasterService';
import { inventoryService } from '../services/inventoryService';
import {
  productionService, ProductionDraftPayload, ProductionKind, ProductionRecord, ProductionStatus,
} from '../services/productionService';
import { getApiErrorMessage } from '../utils/errors';
import { useAuth } from '../context/AuthContext';
import { compatibleUnits } from '../utils/productionUnits.js';
import { validateProductionForm } from '../utils/productionForm.js';
import { createDraftAttempt } from '../utils/productionSubmit.js';

type Item = { id: number; item_code: string; item_name: string; item_type: string; base_unit: string; is_active: boolean };
type InputRow = { item_id: number | ''; quantity: string; unit: string };
type FormState = {
  kind: ProductionKind;
  production_date: string;
  finished_item_id: number | '';
  output_quantity: string;
  output_unit: string;
  wastage_quantity: string;
  wastage_unit: string;
  wastage_reason: string;
  source_production_id: number | '';
  notes: string;
  // PROCESSING: every row is a raw material or packaging input.
  // PACKING: row 0 is the bulk product, the remaining rows are packaging materials.
  inputs: InputRow[];
};

const PAGE_SIZE = 25;
const STATUSES: ProductionStatus[] = ['DRAFT', 'POSTED', 'CANCELLED', 'REVERSED'];
const RAW_TYPES = ['RAW_MATERIAL', 'AGRICULTURAL_COMMODITY'];
const BULK_TYPES = ['FINISHED_GOOD', 'PURCHASED_PRODUCT'];
const KIND_LABEL: Record<ProductionKind, string> = { PROCESSING: 'Processing', PACKING: 'Packing' };

function newKey() {
  return globalThis.crypto?.randomUUID?.() ?? `production-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}
function today() { return new Date().toISOString().slice(0, 10); }
function emptyRow(): InputRow { return { item_id: '', quantity: '', unit: 'KG' }; }
function emptyForm(kind: ProductionKind): FormState {
  return {
    kind, production_date: today(), finished_item_id: '', output_quantity: '', output_unit: 'KG',
    wastage_quantity: '0', wastage_unit: 'KG', wastage_reason: '', source_production_id: '', notes: '',
    inputs: [emptyRow()],
  };
}
function fmtDate(value?: string | null) { return value ? new Date(value).toLocaleString() : '—'; }
function statusClass(status: string) {
  if (status === 'POSTED') return 'badge badge-success';
  if (status === 'DRAFT') return 'badge badge-warning';
  return 'badge badge-muted';
}
function FieldError({ errors, name }: { errors: Record<string, string>; name: string }) {
  return errors[name] ? <span className="form-error" role="alert">{errors[name]}</span> : null;
}

export default function Production() {
  const { user } = useAuth();
  const canWrite = ['FPO Admin', 'Manager'].includes(user?.role?.name || '');
  const [searchParams, setSearchParams] = useSearchParams();

  const [kind, setKind] = useState<ProductionKind>('PROCESSING');
  const [items, setItems] = useState<Item[]>([]);
  const [stock, setStock] = useState<Record<number, string>>({});
  const [records, setRecords] = useState<ProductionRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<ProductionStatus | ''>('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [search, setSearch] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [selected, setSelected] = useState<ProductionRecord | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [reverseReason, setReverseReason] = useState('');
  const [showReverse, setShowReverse] = useState(false);

  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState<FormState>(emptyForm('PROCESSING'));
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [processingSources, setProcessingSources] = useState<ProductionRecord[]>([]);
  // One idempotency key per form session for a new draft (see utils/productionSubmit.js).
  const draftAttempt = useRef(createDraftAttempt(newKey));
  const savingRef = useRef(false);

  const loadReference = async () => {
    try {
      const [itemResponse, balanceResponse] = await Promise.all([
        cropMasterService.getItems({ is_active: 'true' }), inventoryService.getBalances(),
      ]);
      setItems(itemResponse.data);
      setStock(Object.fromEntries(balanceResponse.data.map(row => [row.item_id, String(row.current_balance)])));
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load items and stock'));
    }
  };

  const loadList = async () => {
    setLoading(true);
    try {
      const response = await productionService.paginated({
        page, page_size: PAGE_SIZE, kind, status: statusFilter,
        date_from: dateFrom || undefined, date_to: dateTo || undefined, search: appliedSearch || undefined,
      });
      setRecords(response.data.items);
      setTotal(response.data.total);
      setError(null);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load Production & Packing'));
    } finally { setLoading(false); }
  };

  useEffect(() => { void loadReference(); }, []);
  useEffect(() => { void loadList(); }, [kind, page, statusFilter, dateFrom, dateTo, appliedSearch]);
  useEffect(() => {
    const handle = setTimeout(() => { setPage(1); setAppliedSearch(search.trim()); }, 300);
    return () => clearTimeout(handle);
  }, [search]);

  const openRecord = async (id: number) => {
    setActionError(null); setShowReverse(false); setReverseReason('');
    try {
      const record = (await productionService.get(id)).data;
      setSelected(record);
      setKind(record.kind);
    } catch (err) { setError(getApiErrorMessage(err, 'Failed to load production details')); }
  };

  // Deep link from the inventory ledger: /production?id=<id>
  const idParam = searchParams.get('id');
  useEffect(() => {
    const id = Number(idParam);
    if (id > 0) void openRecord(id);
  }, [idParam]);

  const closeRecord = () => {
    setSelected(null);
    if (searchParams.has('id')) { searchParams.delete('id'); setSearchParams(searchParams, { replace: true }); }
  };

  const rawOrPackaging = useMemo(() => items.filter(i => [...RAW_TYPES, 'PACKAGING_MATERIAL'].includes(i.item_type)), [items]);
  const packaging = useMemo(() => items.filter(i => i.item_type === 'PACKAGING_MATERIAL'), [items]);
  const bulkItems = useMemo(() => items.filter(i => BULK_TYPES.includes(i.item_type)), [items]);
  const finishedGoods = useMemo(() => items.filter(i => i.item_type === 'FINISHED_GOOD'), [items]);
  const itemById = (id: number | '') => items.find(i => i.id === id);

  const wastageBase = form.kind === 'PACKING' ? itemById(form.inputs[0]?.item_id) : itemById(form.finished_item_id);
  const bulkItem = form.kind === 'PACKING' ? itemById(form.inputs[0]?.item_id) : undefined;
  const sourceOptions = processingSources.filter(r => r.finished_item_id === form.inputs[0]?.item_id);

  const loadProcessingSources = async () => {
    try {
      const response = await productionService.paginated({ kind: 'PROCESSING', status: 'POSTED', page: 1, page_size: 100 });
      setProcessingSources(response.data.items);
    } catch { setProcessingSources([]); }
  };

  const beginNew = () => {
    if (savingRef.current) return;
    draftAttempt.current.begin();
    setEditingId(null);
    setForm(emptyForm(kind));
    setFieldErrors({}); setFormError(null);
    if (kind === 'PACKING') void loadProcessingSources();
    setShowForm(true);
  };

  const beginEdit = (record: ProductionRecord) => {
    const inputs = record.inputs.map(line => ({ item_id: line.item_id, quantity: String(line.quantity), unit: line.unit }));
    if (record.kind === 'PACKING') {
      const bulkIndex = record.inputs.findIndex(line => BULK_TYPES.includes(line.item_type));
      if (bulkIndex > 0) inputs.unshift(...inputs.splice(bulkIndex, 1));
    }
    if (savingRef.current) return;
    draftAttempt.current.begin(record.id);
    setEditingId(record.id);
    setForm({
      kind: record.kind, production_date: record.production_date, finished_item_id: record.finished_item_id,
      output_quantity: String(record.output_quantity), output_unit: record.output_unit,
      wastage_quantity: String(record.wastage_quantity), wastage_unit: record.wastage_unit,
      wastage_reason: record.wastage_reason ?? '', source_production_id: record.source_production_id ?? '',
      notes: record.notes ?? '', inputs: inputs.length ? inputs : [emptyRow()],
    });
    setFieldErrors({}); setFormError(null);
    if (record.kind === 'PACKING') void loadProcessingSources();
    setShowForm(true);
  };

  const updateInput = (index: number, changes: Partial<InputRow>) => setForm(current => ({
    ...current, inputs: current.inputs.map((line, row) => row === index ? { ...line, ...changes } : line),
  }));

  const setBulk = (id: number) => {
    const item = itemById(id);
    setForm(current => ({
      ...current,
      inputs: [{ item_id: item?.id ?? '', quantity: current.inputs[0]?.quantity ?? '', unit: item?.base_unit ?? 'KG' }, ...current.inputs.slice(1)],
      wastage_unit: item?.base_unit ?? 'KG',
      source_production_id: '',
    }));
  };

  const buildPayload = (): ProductionDraftPayload => ({
    kind: form.kind,
    production_date: form.production_date,
    finished_item_id: Number(form.finished_item_id),
    output_quantity: form.output_quantity,
    output_unit: form.output_unit,
    inputs: form.inputs.map(line => ({ item_id: Number(line.item_id), quantity: line.quantity, unit: line.unit })),
    wastage_quantity: form.wastage_quantity,
    wastage_unit: form.wastage_unit,
    wastage_reason: form.wastage_reason.trim() || undefined,
    source_production_id: form.kind === 'PACKING' && form.source_production_id ? Number(form.source_production_id) : undefined,
    notes: form.notes.trim() || undefined,
  });

  const save = async (andPost: boolean) => {
    if (savingRef.current) return;
    setFormError(null);
    const errors = validateProductionForm(form);
    setFieldErrors(errors);
    if (Object.keys(errors).length) { setFormError('Fix the highlighted fields.'); return; }
    const payload = buildPayload();
    savingRef.current = true; setSaving(true);
    let saved: ProductionRecord | null = null;
    try {
      const attempt = draftAttempt.current;
      const draftId = attempt.draftId;
      if (draftId !== null) {
        saved = (await productionService.updateDraft(draftId, payload)).data;
      } else {
        const key = attempt.keyFor(JSON.stringify(payload));
        try {
          saved = (await productionService.createDraft(payload, key)).data;
        } catch (createErr) {
          attempt.createFailed((createErr as { response?: { status?: number } })?.response?.status);
          throw createErr;
        }
        // From now on further saves of this record (including a retry after a failed post) update the stored draft.
        attempt.created(saved.id);
        setEditingId(saved.id);
      }
      if (andPost) saved = (await productionService.post(saved.id)).data;
      setShowForm(false);
      setNotice(andPost ? `${saved.reference_no} posted to inventory` : `${saved.reference_no} saved as draft`);
      setSelected(saved);
      await Promise.all([loadList(), loadReference()]);
    } catch (err) {
      const message = getApiErrorMessage(err, andPost ? 'Posting failed' : 'Saving draft failed');
      setFormError(saved && andPost ? `Draft ${saved.reference_no} was saved but posting failed: ${message}` : message);
    } finally { savingRef.current = false; setSaving(false); }
  };

  const runAction = async (action: 'post' | 'cancel' | 'reverse') => {
    if (!selected || actionBusy) return;
    if (action === 'reverse' && reverseReason.trim().length < 3) { setActionError('Enter a reversal reason of at least 3 characters.'); return; }
    if (action === 'cancel' && !window.confirm(`Cancel draft ${selected.reference_no}? It will not affect stock.`)) return;
    setActionBusy(true); setActionError(null);
    try {
      const response = action === 'post' ? await productionService.post(selected.id)
        : action === 'cancel' ? await productionService.cancel(selected.id)
        : await productionService.reverse(selected.id, reverseReason.trim());
      setShowReverse(false); setReverseReason('');
      setNotice(`${response.data.reference_no} ${action === 'post' ? 'posted' : action === 'cancel' ? 'cancelled' : 'reversed'}`);
      setSelected((await productionService.get(selected.id)).data);
      await Promise.all([loadList(), loadReference()]);
    } catch (err) {
      setActionError(getApiErrorMessage(err, `Failed to ${action} record`));
    } finally { setActionBusy(false); }
  };

  const switchKind = (next: ProductionKind) => { setKind(next); setPage(1); };
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const inputSummary = (record: ProductionRecord) => record.inputs.map(line => `${line.item_name} ${line.quantity} ${line.unit}`).join(', ');

  const inputRowsStart = form.kind === 'PACKING' ? 1 : 0;
  const rowOptions = form.kind === 'PACKING' ? packaging : rawOrPackaging;

  return <RoleGuard allowedRoles={['FPO Admin', 'Manager', 'Accountant', 'Viewer']}>
    <div className="page-wrapper">
      <div className="page-header">
        <div><h2 className="page-title">Production &amp; Packing</h2><p className="page-subtitle">Drafts do not affect stock. Posting consumes inputs and adds output atomically; posted records are corrected by reversal.</p></div>
        {canWrite && <button className="btn btn-primary" onClick={beginNew}>New {KIND_LABEL[kind].toLowerCase()} draft</button>}
      </div>

      <div className="flex items-center gap-2" style={{ marginBottom: 12 }} role="tablist">
        {(['PROCESSING', 'PACKING'] as ProductionKind[]).map(k => <button key={k} role="tab" aria-selected={kind === k}
          className={`btn ${kind === k ? 'btn-primary' : 'btn-secondary'}`} onClick={() => switchKind(k)}>{KIND_LABEL[k]}</button>)}
      </div>

      {error && <div className="error-banner" role="alert" style={{ marginBottom: 12 }}>{error}</div>}
      {notice && <div className="success-banner" style={{ marginBottom: 12 }}>{notice}</div>}

      <div className="table-toolbar" style={{ marginBottom: 12 }}>
        <input type="search" className="search-input" placeholder="Search reference, product or notes..." value={search} onChange={e => setSearch(e.target.value)} />
        <select className="form-select" style={{ maxWidth: 180 }} aria-label="Filter by status" value={statusFilter} onChange={e => { setPage(1); setStatusFilter(e.target.value as ProductionStatus | ''); }}>
          <option value="">All statuses</option>{STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
        </select>
        <label className="flex items-center gap-2">From <input className="form-input" type="date" value={dateFrom} onChange={e => { setPage(1); setDateFrom(e.target.value); }} /></label>
        <label className="flex items-center gap-2">To <input className="form-input" type="date" value={dateTo} onChange={e => { setPage(1); setDateTo(e.target.value); }} /></label>
      </div>

      {loading ? <div className="table-skeleton"><div className="skeleton-row" /><div className="skeleton-row" /></div> : records.length === 0 ?
        <div className="empty-state">No {KIND_LABEL[kind].toLowerCase()} records found.</div> :
        <div className="table-container"><table className="data-table"><thead><tr><th>Reference</th><th>Date</th><th>Input</th><th>Output</th><th>Quantity</th><th>Wastage</th><th>Status</th><th className="text-right">Actions</th></tr></thead><tbody>
          {records.map(record => <tr key={record.id}>
            <td>{record.reference_no}</td><td>{record.production_date}</td>
            <td>{inputSummary(record)}</td><td>{record.finished_item_name}</td>
            <td>{record.output_quantity} {record.output_unit}</td>
            <td>{record.wastage_quantity} {record.wastage_unit}</td>
            <td><span className={statusClass(record.status)}>{record.status}</span></td>
            <td className="text-right">
              <button className="btn btn-secondary" onClick={() => void openRecord(record.id)}>View</button>{' '}
              {canWrite && record.status === 'DRAFT' && <button className="btn btn-secondary" onClick={() => beginEdit(record)}>Edit draft</button>}
            </td>
          </tr>)}
        </tbody></table></div>}
      {!loading && total > PAGE_SIZE && <div className="flex items-center gap-4" style={{ marginTop: 12, justifyContent: 'flex-end' }}>
        <button className="btn btn-secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
        <span>Page {page} of {pageCount}</span>
        <button className="btn btn-secondary" disabled={page >= pageCount} onClick={() => setPage(page + 1)}>Next</button>
      </div>}

      {selected && <div className="stat-card" style={{ marginTop: 20 }}>
        <div className="page-header">
          <div><h3>{selected.reference_no} · {KIND_LABEL[selected.kind]} · {selected.finished_item_name}</h3>
            <p>{selected.production_date} · <span className={statusClass(selected.status)}>{selected.status}</span></p></div>
          <div className="flex items-center gap-2">
            {canWrite && selected.status === 'DRAFT' && <>
              <button className="btn btn-secondary" disabled={actionBusy} onClick={() => beginEdit(selected)}>Edit draft</button>
              <button className="btn btn-primary" disabled={actionBusy} onClick={() => void runAction('post')}>{actionBusy ? 'Working…' : 'Post'}</button>
              <button className="btn btn-secondary" disabled={actionBusy} onClick={() => void runAction('cancel')}>Cancel draft</button>
            </>}
            {canWrite && selected.status === 'POSTED' && <button className="btn btn-secondary" disabled={actionBusy} onClick={() => setShowReverse(v => !v)}>Reverse</button>}
            <button className="btn btn-secondary" onClick={closeRecord}>Close</button>
          </div>
        </div>
        {actionError && <div className="error-banner" role="alert">{actionError}</div>}
        {showReverse && <div className="form-grid" style={{ marginBottom: 12 }}>
          <label><span className="form-label">Reversal reason</span><input className="form-input" maxLength={500} value={reverseReason} onChange={e => setReverseReason(e.target.value)} /></label>
          <div className="form-actions"><button className="btn btn-primary" disabled={actionBusy} onClick={() => void runAction('reverse')}>{actionBusy ? 'Reversing…' : 'Confirm reversal'}</button></div>
        </div>}
        <p>Output: {selected.output_quantity} {selected.output_unit} ({selected.output_base_quantity} {selected.base_unit})</p>
        <p>Wastage: {selected.wastage_quantity} {selected.wastage_unit}{selected.wastage_reason ? ` · ${selected.wastage_reason}` : ''}</p>
        {selected.source_reference_no && <p>Source processing: <a href={`/production?id=${selected.source_production_id}`} onClick={e => { e.preventDefault(); setSearchParams({ id: String(selected.source_production_id) }); }}>{selected.source_reference_no}</a></p>}
        <h4>Inputs</h4>
        <ul>{selected.inputs.map(line => <li key={line.id}>{line.item_name} ({line.item_type}): {line.quantity} {line.unit} = {line.base_quantity} {line.base_unit}</li>)}</ul>
        {selected.kind === 'PROCESSING' && <>
          <h4>Linked packing</h4>
          {selected.linked_packing?.length ? <ul>{selected.linked_packing.map(p => <li key={p.id}>
            <a href={`/production?id=${p.id}`} onClick={e => { e.preventDefault(); setSearchParams({ id: String(p.id) }); }}>{p.reference_no}</a> · {p.production_date} · {p.finished_item_name} {p.output_quantity} {p.output_unit} · {p.status}
          </li>)}</ul> : <p className="text-sm text-gray-400">No packing records linked.</p>}
        </>}
        <h4>Stock movements</h4>
        {selected.movements?.length ? <div className="table-container"><table className="data-table"><thead><tr><th>#</th><th>Item</th><th>Direction</th><th>Quantity</th><th>Reverses</th><th>When</th></tr></thead><tbody>
          {selected.movements.map(m => <tr key={m.id}><td>{m.id}</td><td>{m.item_name}</td><td>{m.transaction_type}</td><td>{m.quantity}</td><td>{m.reverses_id ? `#${m.reverses_id}` : '—'}</td><td>{fmtDate(m.created_at)}</td></tr>)}
        </tbody></table></div> : <p className="text-sm text-gray-400">No stock movements (drafts and cancelled records do not affect stock).</p>}
        <h4>Audit trail</h4>
        <ul className="text-sm">
          <li>Created {fmtDate(selected.created_at)}{selected.created_by ? ` by user #${selected.created_by}` : ''}</li>
          {selected.posted_at && <li>Posted {fmtDate(selected.posted_at)}{selected.posted_by ? ` by user #${selected.posted_by}` : ''}</li>}
          {selected.cancelled_at && <li>Cancelled {fmtDate(selected.cancelled_at)}{selected.cancelled_by ? ` by user #${selected.cancelled_by}` : ''}</li>}
          {selected.reversed_at && <li>Reversed {fmtDate(selected.reversed_at)}{selected.reversed_by ? ` by user #${selected.reversed_by}` : ''} · {selected.reversal_reason}</li>}
        </ul>
        {selected.notes && <p>Notes: {selected.notes}</p>}
      </div>}

      {showForm && <div className="modal-overlay" onMouseDown={() => !saving && setShowForm(false)}>
        <form className="modal-card modal-card--lg" onSubmit={e => { e.preventDefault(); void save(false); }} onMouseDown={e => e.stopPropagation()} noValidate>
          <h3>{editingId ? 'Edit' : 'New'} {KIND_LABEL[form.kind].toLowerCase()} draft</h3>
          {formError && <div className="error-banner" role="alert">{formError}</div>}
          <div className="form-grid">
            <label><span className="form-label">Date</span><input className="form-input" type="date" value={form.production_date} onChange={e => setForm({ ...form, production_date: e.target.value })} /><FieldError errors={fieldErrors} name="production_date" /></label>
          </div>

          {form.kind === 'PACKING' && <>
            <h4>Bulk product</h4>
            <div className="form-grid">
              <label><span className="form-label">Processed or purchased bulk product</span><select className="form-select" value={form.inputs[0]?.item_id ?? ''} onChange={e => setBulk(Number(e.target.value))}>
                <option value="">Select bulk product</option>{bulkItems.map(i => <option key={i.id} value={i.id}>{i.item_name} ({i.item_code}) · {i.item_type === 'PURCHASED_PRODUCT' ? 'purchased' : 'processed'}</option>)}
              </select><FieldError errors={fieldErrors} name="inputs.0.item_id" />
                {bulkItem && <span className="text-sm text-gray-400">Available: {stock[bulkItem.id] ?? '0'} {bulkItem.base_unit}</span>}</label>
              <label><span className="form-label">Input quantity</span><input className="form-input" inputMode="decimal" value={form.inputs[0]?.quantity ?? ''} onChange={e => updateInput(0, { quantity: e.target.value })} /><FieldError errors={fieldErrors} name="inputs.0.quantity" /></label>
              <label><span className="form-label">Unit</span><select className="form-select" value={form.inputs[0]?.unit ?? 'KG'} onChange={e => updateInput(0, { unit: e.target.value })}>{compatibleUnits(bulkItem?.base_unit ?? 'KG').map(u => <option key={u}>{u}</option>)}</select></label>
              <label><span className="form-label">Source processing (optional)</span><select className="form-select" value={form.source_production_id} onChange={e => setForm({ ...form, source_production_id: e.target.value ? Number(e.target.value) : '' })} disabled={!bulkItem}>
                <option value="">None / purchased bulk</option>{sourceOptions.map(r => <option key={r.id} value={r.id}>{r.reference_no} · {r.production_date} · {r.output_quantity} {r.output_unit}</option>)}
              </select></label>
            </div>
          </>}

          <h4>{form.kind === 'PACKING' ? 'Packaging materials' : 'Raw materials and packaging'}</h4>
          {form.inputs.map((line, index) => index < inputRowsStart ? null : <div className="form-grid" key={index}>
            <label><span className="form-label">{form.kind === 'PACKING' ? 'Packaging' : 'Material'}</span><select className="form-select" value={line.item_id} onChange={e => { const item = itemById(Number(e.target.value)); updateInput(index, { item_id: item?.id ?? '', unit: item?.base_unit ?? 'KG' }); }}>
              <option value="">Select item</option>{rowOptions.map(i => <option key={i.id} value={i.id}>{i.item_name} ({i.item_code}){i.item_type === 'PACKAGING_MATERIAL' && form.kind === 'PROCESSING' ? ' · packaging' : ''}</option>)}
            </select><FieldError errors={fieldErrors} name={`inputs.${index}.item_id`} /></label>
            <label><span className="form-label">Quantity</span><input className="form-input" inputMode="decimal" value={line.quantity} onChange={e => updateInput(index, { quantity: e.target.value })} /><FieldError errors={fieldErrors} name={`inputs.${index}.quantity`} /></label>
            <label><span className="form-label">Unit</span><select className="form-select" value={line.unit} onChange={e => updateInput(index, { unit: e.target.value })}>{compatibleUnits(itemById(line.item_id)?.base_unit ?? 'KG').map(u => <option key={u}>{u}</option>)}</select></label>
            <button type="button" className="btn btn-secondary" onClick={() => setForm({ ...form, inputs: form.inputs.filter((_, row) => row !== index) })} disabled={form.kind === 'PROCESSING' && form.inputs.length === 1}>Remove</button>
          </div>)}
          <FieldError errors={fieldErrors} name="inputs" />
          <div><button type="button" className="btn btn-secondary" onClick={() => setForm({ ...form, inputs: [...form.inputs, emptyRow()] })}>Add {form.kind === 'PACKING' ? 'packaging' : 'material'} row</button></div>

          <h4>{form.kind === 'PACKING' ? 'Packed product' : 'Output product'}</h4>
          <div className="form-grid">
            <label><span className="form-label">Product</span><select className="form-select" value={form.finished_item_id} onChange={e => {
              const item = finishedGoods.find(i => i.id === Number(e.target.value));
              setForm({ ...form, finished_item_id: item?.id ?? '', output_unit: item?.base_unit ?? 'KG', ...(form.kind === 'PROCESSING' ? { wastage_unit: item?.base_unit ?? 'KG' } : {}) });
            }}><option value="">Select product</option>{finishedGoods.filter(i => form.kind !== 'PACKING' || i.id !== form.inputs[0]?.item_id).map(i => <option key={i.id} value={i.id}>{i.item_name} ({i.item_code}) · {i.base_unit}</option>)}</select><FieldError errors={fieldErrors} name="finished_item_id" /></label>
            <label><span className="form-label">Output quantity</span><input className="form-input" inputMode="decimal" value={form.output_quantity} onChange={e => setForm({ ...form, output_quantity: e.target.value })} /><FieldError errors={fieldErrors} name="output_quantity" /></label>
            <label><span className="form-label">Output unit</span><select className="form-select" value={form.output_unit} onChange={e => setForm({ ...form, output_unit: e.target.value })}>{compatibleUnits(itemById(form.finished_item_id)?.base_unit ?? 'KG').map(u => <option key={u}>{u}</option>)}</select></label>
          </div>

          <h4>Wastage</h4>
          <div className="form-grid">
            <label><span className="form-label">Wastage quantity (required, 0 allowed)</span><input className="form-input" inputMode="decimal" value={form.wastage_quantity} onChange={e => setForm({ ...form, wastage_quantity: e.target.value })} /><FieldError errors={fieldErrors} name="wastage_quantity" /></label>
            <label><span className="form-label">Wastage unit</span><select className="form-select" value={form.wastage_unit} onChange={e => setForm({ ...form, wastage_unit: e.target.value })}>{compatibleUnits(wastageBase?.base_unit ?? 'KG').map(u => <option key={u}>{u}</option>)}</select></label>
            <label><span className="form-label">Wastage reason{Number(form.wastage_quantity) > 0 ? ' (required)' : ''}</span><input className="form-input" maxLength={500} value={form.wastage_reason} onChange={e => setForm({ ...form, wastage_reason: e.target.value })} /><FieldError errors={fieldErrors} name="wastage_reason" /></label>
          </div>
          <label><span className="form-label">Notes</span><textarea className="form-input" maxLength={1000} value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} /></label>
          <p className="page-subtitle">Saving a draft does not change stock. Posting consumes the inputs and adds the output in one transaction.</p>
          <div className="form-actions">
            <button type="button" className="btn btn-secondary" onClick={() => setShowForm(false)} disabled={saving}>Close</button>
            <button type="submit" className="btn btn-secondary" disabled={saving}>{saving ? 'Saving…' : 'Save draft'}</button>
            <button type="button" className="btn btn-primary" disabled={saving} onClick={() => void save(true)}>{saving ? 'Posting…' : 'Save & post'}</button>
          </div>
        </form>
      </div>}
    </div>
  </RoleGuard>;
}
