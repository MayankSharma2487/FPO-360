import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { RoleGuard } from '../components/RoleGuard';
import { farmerService } from '../services/farmerService';
import { getApiErrorMessage } from '../utils/errors';

export default function FarmerDetails() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [farmer, setFarmer] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    farmerService.getFarmer(Number(id)).then((response) => setFarmer(response.data))
      .catch((err) => setError(getApiErrorMessage(err, 'Failed to load farmer details')))
      .finally(() => setLoading(false));
  }, [id]);

  const field = (label: string, value: unknown) => <div className="detail-field" key={label}><span className="detail-label">{label}</span><span>{value == null || value === '' ? '—' : String(value)}</span></div>;

  return (
    <RoleGuard allowedRoles={['Super Admin', 'FPO Admin', 'Manager', 'Accountant', 'Viewer']}>
      <div className="page-wrapper">
        <div className="page-header"><div><h2 className="page-title">Farmer Details</h2><p className="page-subtitle">Farmer identity, land, crops and shareholder record</p></div><button className="btn btn-secondary" onClick={() => navigate('/farmers')}>Back to Farmers</button></div>
        {loading ? <div className="table-skeleton"><div className="skeleton-row" /><div className="skeleton-row" /></div> : error ? <div className="error-banner" role="alert">{error}</div> : farmer && <>
          <section className="detail-card"><h3>Farmer</h3><div className="detail-grid">
            {field('Farmer Code', farmer.farmer_code)}{field('Farmer Name', farmer.farmer_name)}{field("Father's / Husband's Name", farmer.father_husband_name)}{field('Mobile Number', farmer.mobile_number)}{field('Gender', farmer.gender)}{field('Date of Birth', farmer.date_of_birth?.slice(0, 10))}{field('Aadhaar Number', farmer.aadhaar_number)}{field('Village', farmer.village_name)}{field('Status', farmer.is_active ? 'Active' : 'Inactive')}
          </div></section>
          <section className="detail-card"><h3>Land Details</h3><div className="detail-grid">
            {field('Ownership Type', farmer.land_ownership_type)}{field('Owned Land (Acres)', farmer.owned_land_acres)}{field('Leased Land (Acres)', farmer.leased_land_acres)}{field('Total Cultivated Area (Acres)', farmer.total_cultivated_area_acres)}{field('Area Difference Explanation', farmer.land_area_explanation)}{field('Calculated Landholding (Hectares)', farmer.total_cultivated_area_acres == null ? null : (Number(farmer.total_cultivated_area_acres) * 0.40468564224).toFixed(2))}{field('Farmer Category (automatic)', farmer.farmer_category)}
            {farmer.land_holding_acres != null && field('Legacy Land Holding (unclassified acres)', farmer.land_holding_acres)}
          </div></section>
          <section className="detail-card"><h3>Shareholder</h3>{farmer.shareholder ? <div className="detail-grid">
            {field('Shareholder Number', farmer.shareholder.shareholder_no)}{field('Share Count', farmer.shareholder.share_count)}{field('Share Value', farmer.shareholder.share_value)}{field('Total Share Capital', farmer.shareholder.total_share_capital)}{field('Shareholder Status', farmer.shareholder.is_active ? 'Active' : 'Inactive')}
          </div> : <p>No linked shareholder record.</p>}</section>
          <section className="detail-card"><h3>Farmer Crops</h3>{farmer.farmer_crops?.length ? <div className="table-wrapper"><table className="data-table"><thead><tr><th>Crop</th><th>Season</th><th>Year</th><th>Area (Acres)</th><th>Status</th></tr></thead><tbody>{farmer.farmer_crops.map((crop: any) => <tr key={crop.id}><td>{crop.crop_name || `Item ${crop.crop_id}`}</td><td>{crop.season || '—'}</td><td>{crop.year}</td><td>{crop.area_acres ?? '—'}</td><td>{crop.is_active ? 'Active' : 'Inactive'}</td></tr>)}</tbody></table></div> : <p>No farmer crop records.</p>}</section>
        </>}
      </div>
    </RoleGuard>
  );
}
