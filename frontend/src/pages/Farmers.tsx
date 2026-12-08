import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { RoleGuard } from '../components/RoleGuard';
import { FarmerForm } from '../components/FarmerForm';
import { farmerService } from '../services/farmerService';
import { villageService } from '../services/villageService';
import { useAuth } from '../context/AuthContext';
import { ActionsMenu } from '../components/ActionsMenu';
import { getApiErrorMessage } from '../utils/errors';

interface Farmer {
  id: number;
  farmer_code: string;
  farmer_name: string;
  mobile_number: string;
  village_id?: number | null;
  village_name?: string | null;
  total_cultivated_area_acres?: number | string | null;
  land_holding_acres?: number | null;
  farmer_category?: string | null;
  is_shareholder?: boolean | null;
  is_active: boolean;
}

export default function Farmers() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const role = user?.role?.name;
  const isSuperAdmin = role === 'Super Admin';
  const canManage = ['Super Admin', 'FPO Admin', 'Manager'].includes(role || '');
  const [farmers, setFarmers] = useState<Farmer[]>([]);
  const [villages, setVillages] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 25;
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [activeFilter, setActiveFilter] = useState('');
  const [villageFilter, setVillageFilter] = useState('');
  const [genderFilter, setGenderFilter] = useState('');
  const [shareholderFilter, setShareholderFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editingFarmer, setEditingFarmer] = useState<Partial<Farmer> | null>(null);

  const loadFarmers = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params: Record<string, unknown> = { page, page_size: pageSize };
    if (search.trim()) params.search = search.trim();
    if (activeFilter !== '') params.is_active = activeFilter;
    if (villageFilter) params.village_id = Number(villageFilter);
    if (genderFilter) params.gender = genderFilter;
    if (shareholderFilter !== '') params.is_shareholder = shareholderFilter;
    if (categoryFilter) params.farmer_category = categoryFilter;
    try {
      const response = await farmerService.getFarmersPage(params);
      setFarmers(response.data.items);
      setTotal(response.data.total);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load farmers'));
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, search, activeFilter, villageFilter, genderFilter, shareholderFilter, categoryFilter]);

  useEffect(() => { loadFarmers(); }, [loadFarmers]);
  useEffect(() => {
    villageService.getVillages().then((response) => setVillages(response.data)).catch(() => setVillages([]));
  }, []);

  const resetPage = (setter: (value: string) => void, value: string) => { setter(value); setPage(1); };
  const handleToggle = async (id: number, currentActive: boolean) => {
    if (!confirm(`Are you sure you want to ${currentActive ? 'deactivate' : 'activate'} this farmer?`)) return;
    try {
      await farmerService.toggleStatus(id, !currentActive);
      setSuccess(`Farmer ${currentActive ? 'deactivated' : 'activated'} successfully`);
      setTimeout(() => setSuccess(null), 3000);
      loadFarmers();
    } catch (err) { setError(getApiErrorMessage(err, 'Failed to update farmer status')); }
  };

  const startEdit = (farmer: Farmer) => { setEditingFarmer(farmer); setShowForm(true); };
  const startCreate = () => { setEditingFarmer(null); setShowForm(true); };
  const pageCount = Math.max(1, Math.ceil(total / pageSize));

  return (
    <RoleGuard allowedRoles={['Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer']}>
      <div className="page-wrapper">
        <div className="page-header">
          <div><h2 className="page-title">Farmers</h2><p className="page-subtitle">Manage farmer records and details</p></div>
          <div className="flex items-center gap-4"><div className="page-count-badge">{total} records</div>{canManage && <button onClick={startCreate} className="btn btn-primary">New Farmer</button>}</div>
        </div>

        <div className="table-toolbar farmer-filters">
          <input type="search" className="search-input" placeholder="Search by name, code, mobile or village..." value={search} onChange={(e) => resetPage(setSearch, e.target.value)} />
          <select aria-label="Filter by status" className="form-select" value={activeFilter} onChange={(e) => resetPage(setActiveFilter, e.target.value)}><option value="">All statuses</option><option value="true">Active</option><option value="false">Inactive</option></select>
          <select aria-label="Filter by village" className="form-select" value={villageFilter} onChange={(e) => resetPage(setVillageFilter, e.target.value)}><option value="">All villages</option>{villages.map((v) => <option key={v.id} value={v.id}>{v.village_name}</option>)}</select>
          <select aria-label="Filter by gender" className="form-select" value={genderFilter} onChange={(e) => resetPage(setGenderFilter, e.target.value)}><option value="">All genders</option><option value="Male">Male</option><option value="Female">Female</option><option value="Other">Other</option></select>
          <select aria-label="Filter by shareholder" className="form-select" value={shareholderFilter} onChange={(e) => resetPage(setShareholderFilter, e.target.value)}><option value="">All farmers</option><option value="true">Shareholders</option><option value="false">Non-shareholders</option></select>
          <select aria-label="Filter by farmer category" className="form-select" value={categoryFilter} onChange={(e) => resetPage(setCategoryFilter, e.target.value)}><option value="">All categories</option>{['Marginal', 'Small', 'Semi-Medium', 'Medium', 'Large'].map((category) => <option key={category}>{category}</option>)}</select>
        </div>

        {error && <div className="error-banner" role="alert">{error}</div>}
        {success && <div className="success-banner" role="status">{success}</div>}
        {loading ? <div className="table-skeleton">{Array.from({ length: 5 }).map((_, i) => <div key={i} className="skeleton-row" />)}</div> : (
          <div className="table-wrapper"><div className="table-scroll"><table className="data-table">
            <thead><tr><th>Code</th><th>Name</th><th>Mobile</th><th>Village</th><th>Category</th><th>Total Cultivated Area</th><th>Status</th><th className="text-right">Actions</th></tr></thead>
            <tbody>{farmers.length === 0 ? <tr><td colSpan={8} className="empty-row">{search || activeFilter || villageFilter || genderFilter || shareholderFilter ? 'No farmers match these filters.' : 'No farmers found.'}</td></tr> : farmers.map((farmer) => (
              <tr key={farmer.id}>
                <td><span className="mono-tag">{farmer.farmer_code}</span></td>
                <td className="primary-cell">{farmer.farmer_name}</td>
                <td>{farmer.mobile_number}</td>
                <td>{farmer.village_name || '—'}</td><td>{farmer.farmer_category || '—'}</td>
                <td>{farmer.total_cultivated_area_acres != null ? `${farmer.total_cultivated_area_acres} ac` : farmer.land_holding_acres != null ? <span title="Unclassified legacy value">Legacy: {farmer.land_holding_acres} ac</span> : '—'}</td>
                <td><span className={`status-pill ${farmer.is_active ? 'status-pill--active' : 'status-pill--inactive'}`}>{farmer.is_active ? 'Active' : 'Inactive'}</span></td>
                <td className="text-right"><ActionsMenu actions={[
                  { label: 'View Details', onClick: () => navigate(`/farmers/${farmer.id}`) },
                  ...(canManage ? [{ label: 'Edit', onClick: () => startEdit(farmer) }] : []),
                  ...(canManage ? [{ label: farmer.is_active ? 'Deactivate' : 'Activate', variant: farmer.is_active ? 'danger' as const : 'success' as const, onClick: () => handleToggle(farmer.id, farmer.is_active) }] : []),
                ]} /></td>
              </tr>
            ))}</tbody>
          </table></div></div>
        )}
        <div className="table-toolbar" style={{ justifyContent: 'space-between' }}><span>Page {page} of {pageCount}</span><div className="flex gap-2"><button className="btn btn-secondary" disabled={loading || page <= 1} onClick={() => setPage((current) => current - 1)}>Previous</button><button className="btn btn-secondary" disabled={loading || page >= pageCount} onClick={() => setPage((current) => current + 1)}>Next</button></div></div>

        {showForm && <div className="modal-overlay" onClick={() => setShowForm(false)}><div className="modal-card modal-card--lg" onClick={(e) => e.stopPropagation()}>
          <div className="modal-header"><div><div className="modal-title">{editingFarmer?.id ? 'Edit Farmer' : 'New Farmer'}</div><p className="modal-subtitle">{editingFarmer?.id ? 'Update farmer details' : 'Add a new farmer to the system'}</p></div><button className="modal-close" onClick={() => setShowForm(false)} aria-label="Close">×</button></div>
          <div className="modal-body"><FarmerForm initialData={editingFarmer} onSubmit={async (data) => {
            if (editingFarmer?.id) await farmerService.updateFarmer(editingFarmer.id, data);
            else await farmerService.createFarmer(data);
            setShowForm(false);
            setSuccess(`Farmer ${editingFarmer?.id ? 'updated' : 'created'} successfully`);
            setTimeout(() => setSuccess(null), 3000);
            await loadFarmers();
          }} onCancel={() => setShowForm(false)} isSuperAdmin={isSuperAdmin} /></div>
        </div></div>}
      </div>
    </RoleGuard>
  );
}
