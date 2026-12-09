import { useCallback, useEffect, useRef, useState } from 'react';
import { RoleGuard } from '../components/RoleGuard';
import { ShareholderForm } from '../components/ShareholderForm';
import {
  shareholderService,
  type EligibleFarmer,
  type Shareholder,
  type ShareholderSummary,
} from '../services/shareholderService';
import { villageService } from '../services/villageService';
import { ActionsMenu } from '../components/ActionsMenu';
import { useAuth } from '../context/AuthContext';
import { getApiErrorMessage } from '../utils/errors';
import { formatRupees } from '../utils/shareholderCapital.js';

const READ_ROLES = ['Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer'];
const WRITE_ROLES = ['Super Admin', 'FPO Admin', 'Manager'];
const PAGE_SIZE = 25;

function formatDate(value: string | null | undefined): string {
  if (!value) return '—';
  const [year, month, day] = value.slice(0, 10).split('-');
  return year && month && day ? `${day}/${month}/${year}` : value;
}

export default function Shareholders() {
  const { user } = useAuth();
  const role = user?.role?.name;
  const canManage = WRITE_ROLES.includes(role || '');

  const [shareholders, setShareholders] = useState<Shareholder[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [villageFilter, setVillageFilter] = useState('');
  const [villages, setVillages] = useState<{ id: number; village_name: string }[]>([]);

  const [summary, setSummary] = useState<ShareholderSummary | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);

  const [eligibleFarmers, setEligibleFarmers] = useState<EligibleFarmer[]>([]);
  const [farmersLoading, setFarmersLoading] = useState(false);
  const [farmersError, setFarmersError] = useState<string | null>(null);

  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Shareholder | null>(null);
  const [viewing, setViewing] = useState<Shareholder | null>(null);
  const [viewLoading, setViewLoading] = useState(false);

  // Ignore responses from superseded list requests (fast typing / paging).
  const listRequest = useRef(0);

  const loadShareholders = useCallback(async () => {
    const requestId = ++listRequest.current;
    setLoading(true);
    try {
      const { data } = await shareholderService.getShareholdersPage({
        page,
        page_size: PAGE_SIZE,
        search: search.trim() || undefined,
        is_active: statusFilter === '' ? undefined : statusFilter === 'true',
        village_id: villageFilter ? Number(villageFilter) : undefined,
      });
      if (requestId !== listRequest.current) return;
      setShareholders(data.items);
      setTotal(data.total);
      setError(null);
    } catch (err) {
      if (requestId !== listRequest.current) return;
      setError(getApiErrorMessage(err, 'Failed to load shareholders'));
    } finally {
      if (requestId === listRequest.current) setLoading(false);
    }
  }, [page, search, statusFilter, villageFilter]);

  const loadSummary = useCallback(async () => {
    try {
      setSummary((await shareholderService.getSummary()).data);
      setSummaryError(null);
    } catch (err) {
      setSummaryError(getApiErrorMessage(err, 'Failed to load shareholder summary'));
    }
  }, []);

  const loadEligibleFarmers = useCallback(async () => {
    if (!canManage) return;
    setFarmersLoading(true);
    try {
      setEligibleFarmers((await shareholderService.getEligibleFarmers()).data);
      setFarmersError(null);
    } catch (err) {
      setEligibleFarmers([]);
      setFarmersError(getApiErrorMessage(err, 'Failed to load eligible farmers'));
    } finally {
      setFarmersLoading(false);
    }
  }, [canManage]);

  useEffect(() => { loadShareholders(); }, [loadShareholders]);
  useEffect(() => { loadSummary(); }, [loadSummary]);
  useEffect(() => {
    villageService.getVillages().then((res) => setVillages(Array.isArray(res.data) ? res.data : [])).catch(() => setVillages([]));
  }, []);

  const resetPage = <T,>(setter: (value: T) => void, value: T) => { setter(value); setPage(1); };

  const flash = (message: string) => {
    setSuccess(message);
    setTimeout(() => setSuccess(null), 3000);
  };

  const refreshAll = async () => {
    await Promise.all([loadShareholders(), loadSummary(), loadEligibleFarmers()]);
  };

  const startCreate = () => {
    setEditing(null);
    setShowForm(true);
    loadEligibleFarmers();
  };

  const startEdit = (shareholder: Shareholder) => {
    setViewing(null);
    setEditing(shareholder);
    setShowForm(true);
  };

  const openDetails = async (shareholder: Shareholder) => {
    setViewing(shareholder);
    setViewLoading(true);
    try {
      setViewing((await shareholderService.getShareholder(shareholder.id)).data);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load shareholder details'));
    } finally {
      setViewLoading(false);
    }
  };

  const handleToggle = async (shareholder: Shareholder) => {
    const next = !shareholder.is_active;
    const verb = next ? 'activate' : 'deactivate';
    if (!window.confirm(`Are you sure you want to ${verb} shareholder ${shareholder.shareholder_no}?`)) return;
    try {
      const { data: updated } = await shareholderService.toggleStatus(shareholder.id, next);
      if (viewing?.id === shareholder.id) setViewing(updated);
      flash(`Shareholder ${next ? 'activated' : 'deactivated'} successfully`);
      await refreshAll();
    } catch (err) {
      setError(getApiErrorMessage(err, `Failed to ${verb} shareholder`));
    }
  };

  const closeForm = () => { setShowForm(false); setEditing(null); };

  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const hasFilters = Boolean(search || statusFilter || villageFilter);

  const kpis = [
    { label: 'Total Shareholders', value: summary ? String(summary.total_shareholders) : '—', description: 'All registered shareholders' },
    { label: 'Active Shareholders', value: summary ? String(summary.active_shareholders) : '—', description: summary ? `${summary.inactive_shareholders} inactive` : '' },
    { label: 'Total Shares', value: summary ? summary.total_shares.toLocaleString('en-IN') : '—', description: 'Shares held by all shareholders' },
    { label: 'Total Share Capital (₹)', value: summary ? formatRupees(summary.total_share_capital) : '—', description: 'Share count × share value' },
  ];

  return (
    <RoleGuard allowedRoles={READ_ROLES}>
      <div className="page-wrapper">
        <div className="page-header">
          <div>
            <h2 className="page-title">Shareholders</h2>
            <p className="page-subtitle">Register farmers as shareholders and manage share capital</p>
          </div>
          <div className="flex items-center gap-4">
            <div className="page-count-badge">{total} records</div>
            {canManage && <button onClick={startCreate} className="btn btn-primary">Register Shareholder</button>}
          </div>
        </div>

        {summaryError && <div className="error-banner" role="alert">{summaryError}</div>}
        <div className="kpi-grid">
          {kpis.map((kpi) => (
            <div key={kpi.label} className="kpi-card">
              <div className="kpi-value">{kpi.value}</div>
              <div className="kpi-label">{kpi.label}</div>
              {kpi.description && <div className="kpi-description">{kpi.description}</div>}
            </div>
          ))}
        </div>

        <div className="table-toolbar farmer-filters">
          <input
            type="search"
            className="search-input"
            placeholder="Search by name, mobile, shareholder or certificate no..."
            value={search}
            onChange={(e) => resetPage(setSearch, e.target.value)}
          />
          <select aria-label="Filter by status" className="form-select" value={statusFilter} onChange={(e) => resetPage(setStatusFilter, e.target.value)}>
            <option value="">All statuses</option>
            <option value="true">Active</option>
            <option value="false">Inactive</option>
          </select>
          <select aria-label="Filter by village" className="form-select" value={villageFilter} onChange={(e) => resetPage(setVillageFilter, e.target.value)}>
            <option value="">All villages</option>
            {villages.map((v) => <option key={v.id} value={v.id}>{v.village_name}</option>)}
          </select>
        </div>

        {error && <div className="error-banner" role="alert">{error}</div>}
        {success && <div className="success-banner" role="status">{success}</div>}

        {loading ? (
          <div className="table-skeleton">{Array.from({ length: 5 }).map((_, i) => <div key={i} className="skeleton-row" />)}</div>
        ) : (
          <div className="table-wrapper"><div className="table-scroll"><table className="data-table">
            <thead>
              <tr>
                <th>Farmer</th><th>Shareholder No</th><th>Certificate No</th><th>Mobile</th><th>Village</th>
                <th className="text-right">Shares</th><th className="text-right">Share Value</th><th className="text-right">Share Capital</th>
                <th>Status</th><th className="text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {shareholders.length === 0 ? (
                <tr><td colSpan={10} className="empty-row">{hasFilters ? 'No shareholders match these filters.' : 'No shareholders found.'}</td></tr>
              ) : shareholders.map((sh) => (
                <tr key={sh.id}>
                  <td className="primary-cell">{sh.farmer_name || '—'}</td>
                  <td><span className="mono-tag">{sh.shareholder_no}</span></td>
                  <td>{sh.share_certificate_no || '—'}</td>
                  <td>{sh.farmer_mobile || '—'}</td>
                  <td>{sh.village_name || '—'}</td>
                  <td className="text-right">{sh.share_count.toLocaleString('en-IN')}</td>
                  <td className="text-right">{formatRupees(sh.share_value)}</td>
                  <td className="text-right">{formatRupees(sh.total_share_capital)}</td>
                  <td><span className={`status-pill ${sh.is_active ? 'status-pill--active' : 'status-pill--inactive'}`}>{sh.is_active ? 'Active' : 'Inactive'}</span></td>
                  <td className="text-right"><ActionsMenu actions={[
                    { label: 'View Details', onClick: () => openDetails(sh) },
                    ...(canManage ? [{ label: 'Edit', onClick: () => startEdit(sh) }] : []),
                    ...(canManage ? [{
                      label: sh.is_active ? 'Deactivate' : 'Activate',
                      variant: sh.is_active ? 'danger' as const : 'success' as const,
                      onClick: () => handleToggle(sh),
                    }] : []),
                  ]} /></td>
                </tr>
              ))}
            </tbody>
          </table></div></div>
        )}

        <div className="table-toolbar" style={{ justifyContent: 'space-between' }}>
          <span>Page {page} of {pageCount}</span>
          <div className="flex gap-2">
            <button className="btn btn-secondary" disabled={loading || page <= 1} onClick={() => setPage((current) => current - 1)}>Previous</button>
            <button className="btn btn-secondary" disabled={loading || page >= pageCount} onClick={() => setPage((current) => current + 1)}>Next</button>
          </div>
        </div>

        {viewing && (
          <div className="modal-overlay" onClick={() => setViewing(null)}>
            <div className="modal-card modal-card--lg" onClick={(e) => e.stopPropagation()}>
              <div className="modal-header">
                <div>
                  <div className="modal-title">Shareholder {viewing.shareholder_no}</div>
                  <p className="modal-subtitle">{viewLoading ? 'Loading latest details…' : 'Shareholder details'}</p>
                </div>
                <button className="modal-close" onClick={() => setViewing(null)} aria-label="Close">×</button>
              </div>
              <div className="modal-body">
                <div className="detail-grid">
                  {[
                    ['Farmer', viewing.farmer_name || '—'],
                    ['Farmer Code', viewing.farmer_code || '—'],
                    ['Mobile', viewing.farmer_mobile || '—'],
                    ['Village', viewing.village_name || '—'],
                    ['Shareholder No', viewing.shareholder_no],
                    ['Certificate No', viewing.share_certificate_no || '—'],
                    ['Joining Date', formatDate(viewing.joining_date)],
                    ['Share Count', viewing.share_count.toLocaleString('en-IN')],
                    ['Share Value', formatRupees(viewing.share_value)],
                    ['Total Share Capital', formatRupees(viewing.total_share_capital)],
                    ['Status', viewing.is_active ? 'Active' : 'Inactive'],
                    ['Farmer Status', viewing.farmer_is_active == null ? '—' : viewing.farmer_is_active ? 'Active' : 'Inactive'],
                  ].map(([label, value]) => (
                    <div key={label} className="detail-field">
                      <span className="detail-label">{label}</span>
                      <span>{value}</span>
                    </div>
                  ))}
                </div>
                <div className="flex gap-3 pt-4">
                  <button type="button" className="btn btn-ghost flex-1" onClick={() => setViewing(null)}>Close</button>
                  {canManage && (
                    <button type="button" className="btn btn-primary flex-1" disabled={viewLoading} onClick={() => startEdit(viewing)}>Edit</button>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {showForm && canManage && (
          <div className="modal-overlay" onClick={closeForm}>
            <div className="modal-card modal-card--lg" onClick={(e) => e.stopPropagation()}>
              <div className="modal-header">
                <div>
                  <div className="modal-title">{editing ? 'Edit Shareholder' : 'Register Shareholder'}</div>
                  <p className="modal-subtitle">{editing ? `Update ${editing.shareholder_no}` : 'Register an active farmer as a shareholder'}</p>
                </div>
                <button className="modal-close" onClick={closeForm} aria-label="Close">×</button>
              </div>
              <div className="modal-body">
                <ShareholderForm
                  key={editing ? `edit-${editing.id}` : 'create'}
                  initialData={editing}
                  eligibleFarmers={eligibleFarmers}
                  farmersLoading={farmersLoading}
                  farmersError={farmersError}
                  onCreate={async (payload) => {
                    const { data: created } = await shareholderService.createShareholder(payload);
                    closeForm();
                    flash(`Shareholder ${created.shareholder_no} registered successfully`);
                    await refreshAll();
                  }}
                  onUpdate={async (id, payload) => {
                    await shareholderService.updateShareholder(id, payload);
                    closeForm();
                    flash('Shareholder updated successfully');
                    await refreshAll();
                  }}
                  onCancel={closeForm}
                />
              </div>
            </div>
          </div>
        )}
      </div>
    </RoleGuard>
  );
}
