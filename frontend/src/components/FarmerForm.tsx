import React, { useEffect, useMemo, useState } from 'react';
import { villageService } from '../services/villageService';
import { getApiErrorMessage } from '../utils/errors';

interface FarmerFormProps {
  initialData?: any;
  onSubmit: (data: any) => Promise<void>;
  onCancel: () => void;
  isSuperAdmin: boolean;
}

export const FarmerForm: React.FC<FarmerFormProps> = ({ initialData, onSubmit, onCancel, isSuperAdmin }) => {
  const isEdit = Boolean(initialData?.id);
  const [formData, setFormData] = useState({
    farmer_name: initialData?.farmer_name || '',
    father_husband_name: initialData?.father_husband_name || '',
    mobile_number: initialData?.mobile_number || '',
    gender: initialData?.gender || '',
    date_of_birth: initialData?.date_of_birth ? initialData.date_of_birth.split('T')[0] : '',
    aadhaar_number: initialData?.aadhaar_number || '',
    village_id: initialData?.village_id ? String(initialData.village_id) : '',
    land_ownership_type: initialData?.land_ownership_type || '',
    owned_land_acres: initialData?.owned_land_acres ?? '',
    leased_land_acres: initialData?.leased_land_acres ?? '',
    total_cultivated_area_acres: initialData?.total_cultivated_area_acres ?? '',
    land_area_explanation: initialData?.land_area_explanation || '',
    is_shareholder: initialData
      ? (initialData.is_shareholder == null ? '' : String(initialData.is_shareholder))
      : '',
    share_count: '',
    share_value: '',
    joining_date: '',
    organization_id: initialData?.organization_id ? String(initialData.organization_id) : '',
  });
  const [villages, setVillages] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadingVillages, setLoadingVillages] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    villageService.getVillages()
      .then((response) => setVillages(response.data))
      .catch((err) => setError(getApiErrorMessage(err, 'Failed to load villages')))
      .finally(() => setLoadingVillages(false));
  }, []);

  const set = (field: string, value: string) => setFormData((current) => ({ ...current, [field]: value }));
  const hasOwnership = Boolean(formData.land_ownership_type);
  const legacyMobileUnchanged = isEdit && formData.mobile_number === initialData?.mobile_number && !/^[6-9][0-9]{9}$/.test(formData.mobile_number);
  const legacyAadhaarUnchanged = isEdit && formData.aadhaar_number === initialData?.aadhaar_number && Boolean(formData.aadhaar_number) && !/^[0-9]{12}$/.test(formData.aadhaar_number);
  const showOwnedArea = ['OWNED', 'BOTH'].includes(formData.land_ownership_type);
  const showLeasedArea = ['LEASED', 'BOTH'].includes(formData.land_ownership_type);
  const categoryHectares = useMemo(() => {
    if (formData.total_cultivated_area_acres === '') return null;
    const acres = Number(formData.total_cultivated_area_acres);
    return Number.isFinite(acres) && acres >= 0 ? acres * 0.40468564224 : null;
  }, [formData.total_cultivated_area_acres]);
  const calculatedCategory = useMemo(() => {
    if (categoryHectares == null) return null;
    if (categoryHectares < 1) return 'Marginal';
    if (categoryHectares < 2) return 'Small';
    if (categoryHectares < 4) return 'Semi-Medium';
    if (categoryHectares < 10) return 'Medium';
    return 'Large';
  }, [categoryHectares]);
  const areasDiffer = useMemo(() => {
    if (!hasOwnership || formData.total_cultivated_area_acres === '') return false;
    const owned = formData.land_ownership_type === 'NO_LAND' || formData.land_ownership_type === 'LEASED'
      ? 0 : Number(formData.owned_land_acres || 0);
    const leased = formData.land_ownership_type === 'NO_LAND' || formData.land_ownership_type === 'OWNED'
      ? 0 : Number(formData.leased_land_acres || 0);
    return Number(formData.total_cultivated_area_acres) !== owned + leased;
  }, [formData, hasOwnership]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setLoading(true);
    const shareholderChoice = formData.is_shareholder === '' ? undefined : formData.is_shareholder === 'true';
    const payload: Record<string, unknown> = {
      farmer_name: formData.farmer_name.trim(),
    };
    if (!isEdit || formData.date_of_birth !== (initialData?.date_of_birth ? initialData.date_of_birth.split('T')[0] : '')) {
      payload.date_of_birth = formData.date_of_birth || null;
    }
    if (!isEdit || formData.father_husband_name !== (initialData?.father_husband_name || '')) payload.father_husband_name = formData.father_husband_name.trim();
    if (!isEdit || formData.mobile_number !== initialData?.mobile_number) payload.mobile_number = formData.mobile_number.trim();
    if (!isEdit || formData.gender !== (initialData?.gender || '')) payload.gender = formData.gender;
    if (!isEdit || formData.aadhaar_number !== (initialData?.aadhaar_number || '')) payload.aadhaar_number = formData.aadhaar_number.trim() || null;
    if (!isEdit || formData.village_id !== (initialData?.village_id ? String(initialData.village_id) : '')) payload.village_id = Number(formData.village_id);
    if (shareholderChoice !== undefined) payload.is_shareholder = shareholderChoice;
    if (hasOwnership) {
      payload.land_ownership_type = formData.land_ownership_type;
      payload.owned_land_acres = formData.land_ownership_type === 'NO_LAND' || formData.land_ownership_type === 'LEASED'
        ? 0 : Number(formData.owned_land_acres);
      payload.leased_land_acres = formData.land_ownership_type === 'NO_LAND' || formData.land_ownership_type === 'OWNED'
        ? 0 : Number(formData.leased_land_acres);
      payload.total_cultivated_area_acres = Number(formData.total_cultivated_area_acres);
      payload.land_area_explanation = formData.land_area_explanation.trim() || null;
    } else if (!isEdit) {
      payload.land_ownership_type = '';
    }
    if (shareholderChoice === true) {
      payload.share_count = formData.share_count ? Number(formData.share_count) : null;
      payload.share_value = formData.share_value ? Number(formData.share_value) : null;
      payload.joining_date = formData.joining_date || null;
    }
    if (isSuperAdmin && formData.organization_id) payload.organization_id = Number(formData.organization_id);
    try {
      await onSubmit(payload);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to save farmer'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      {error && <div className="error-banner" role="alert">{error}</div>}
      <div className="form-grid">
        <div className="form-group">
          <label className="form-label" htmlFor="farmer-name">Farmer Name <span>*</span></label>
          <input id="farmer-name" value={formData.farmer_name} onChange={(e) => set('farmer_name', e.target.value)} required minLength={2} maxLength={150} className="form-input" />
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="farmer-father">Father's / Husband's Name <span>*</span></label>
          <input id="farmer-father" value={formData.father_husband_name} onChange={(e) => set('father_husband_name', e.target.value)} required={!isEdit} minLength={2} maxLength={150} className="form-input" />
        </div>
      </div>

      <div className="form-grid">
        <div className="form-group">
          <label className="form-label" htmlFor="farmer-mobile">Mobile Number <span>*</span></label>
          <input id="farmer-mobile" type="tel" inputMode="numeric" pattern={legacyMobileUnchanged ? undefined : '[6-9][0-9]{9}'} maxLength={legacyMobileUnchanged ? 15 : 10} value={formData.mobile_number} onChange={(e) => set('mobile_number', e.target.value)} required className="form-input" />
          <span className="form-hint">Enter 10 digits beginning with 6, 7, 8 or 9.</span>
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="farmer-gender">Gender <span>*</span></label>
          <select id="farmer-gender" value={formData.gender} onChange={(e) => set('gender', e.target.value)} required={!isEdit} className="form-select">
            <option value="">Select Gender</option><option value="Male">Male</option><option value="Female">Female</option><option value="Other">Other</option>
          </select>
        </div>
      </div>

      <div className="form-grid">
        <div className="form-group">
          <label className="form-label" htmlFor="farmer-dob">Date of Birth</label>
          <input id="farmer-dob" type="date" value={formData.date_of_birth} onChange={(e) => set('date_of_birth', e.target.value)} className="form-input" />
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="farmer-aadhaar">Aadhaar Number</label>
          <input id="farmer-aadhaar" inputMode="numeric" pattern={legacyAadhaarUnchanged ? undefined : '[0-9]{12}'} maxLength={legacyAadhaarUnchanged ? 12 : 12} value={formData.aadhaar_number} onChange={(e) => set('aadhaar_number', e.target.value)} className="form-input" />
          <span className="form-hint">If supplied, enter 12 digits.</span>
        </div>
      </div>

      <div className="form-group">
        <label className="form-label" htmlFor="farmer-village">Village <span>*</span></label>
        <select id="farmer-village" value={formData.village_id} onChange={(e) => set('village_id', e.target.value)} required={!isEdit} disabled={loadingVillages} className="form-select">
          <option value="">{loadingVillages ? 'Loading villages...' : 'Select Village'}</option>
          {villages.map((v) => <option key={v.id} value={v.id}>{v.village_name} ({v.village_code}){v.is_active ? '' : ' — Inactive'}</option>)}
        </select>
      </div>

      <section className="form-section">
        <h3>Land Details</h3>
        {initialData?.land_holding_acres != null && (
          <p className="form-hint">Legacy land holding (unclassified): {initialData.land_holding_acres} acres. This value is retained separately and is not assigned to owned, leased, or cultivated area.</p>
        )}
        <div className="form-group">
          <label className="form-label" htmlFor="land-ownership">Land Ownership Type {!isEdit && <span>*</span>}</label>
          <select id="land-ownership" value={formData.land_ownership_type} onChange={(e) => set('land_ownership_type', e.target.value)} required={!isEdit} className="form-select">
            <option value="">{isEdit ? 'Leave unclassified legacy land unchanged' : 'Select ownership type'}</option>
            <option value="OWNED">Owned</option><option value="LEASED">Leased</option><option value="BOTH">Both</option><option value="NO_LAND">No Land</option>
          </select>
          {isEdit && !formData.land_ownership_type && <span className="form-hint">Choose a type only when entering verified new land details.</span>}
        </div>
        {showOwnedArea && <div className="form-group"><label className="form-label" htmlFor="owned-area">Owned Land (Acres) <span>*</span></label><input id="owned-area" type="number" min="0" step="0.0001" value={formData.owned_land_acres} onChange={(e) => set('owned_land_acres', e.target.value)} required className="form-input" /></div>}
        {showLeasedArea && <div className="form-group"><label className="form-label" htmlFor="leased-area">Leased Land (Acres) <span>*</span></label><input id="leased-area" type="number" min="0" step="0.0001" value={formData.leased_land_acres} onChange={(e) => set('leased_land_acres', e.target.value)} required className="form-input" /></div>}
        {hasOwnership && <>
          <div className="form-group"><label className="form-label" htmlFor="cultivated-area">Total Cultivated Area (Acres) <span>*</span></label><input id="cultivated-area" type="number" min="0" step="0.0001" value={formData.total_cultivated_area_acres} onChange={(e) => set('total_cultivated_area_acres', e.target.value)} required className="form-input" /></div>
          <div className="form-group" role="status" aria-live="polite">
            <span className="form-label">Automatically calculated farmer category</span>
            <p>{calculatedCategory || 'Enter a valid non-negative total cultivated area.'}</p>
            <span className="form-hint">Uses total cultivated area converted to hectares (1 acre = 0.40468564224 ha). The intended owned/leased basis remains a business policy choice.</span>
          </div>
          {areasDiffer && <div className="form-group"><label className="form-label" htmlFor="land-explanation">Explain the area difference <span>*</span></label><textarea id="land-explanation" value={formData.land_area_explanation} onChange={(e) => set('land_area_explanation', e.target.value)} required minLength={1} maxLength={2000} rows={3} className="form-textarea" /></div>}
        </>}
      </section>

      <div className="form-group">
        <label className="form-label" htmlFor="is-shareholder">Is Shareholder {!isEdit && <span>*</span>}</label>
        <select id="is-shareholder" value={formData.is_shareholder} onChange={(e) => set('is_shareholder', e.target.value)} required={!isEdit} className="form-select">
          <option value="">{isEdit ? 'Keep current value' : 'Select Yes or No'}</option><option value="true">Yes</option><option value="false">No</option>
        </select>
        {isEdit && formData.is_shareholder === '' && <span className="form-hint">Existing value is unclassified and will be preserved.</span>}
      </div>
      {formData.is_shareholder === 'true' && (
        <div className="form-grid">
          <div className="form-group"><label className="form-label" htmlFor="share-count">Share Count{!initialData?.is_shareholder && <span> *</span>}</label><input id="share-count" type="number" min="1" step="1" required={!initialData?.is_shareholder} value={formData.share_count} onChange={(e) => set('share_count', e.target.value)} className="form-input" /></div>
          <div className="form-group"><label className="form-label" htmlFor="share-value">Share Value{!initialData?.is_shareholder && <span> *</span>}</label><input id="share-value" type="number" min="0.01" step="0.01" required={!initialData?.is_shareholder} value={formData.share_value} onChange={(e) => set('share_value', e.target.value)} className="form-input" /></div>
          <div className="form-group"><label className="form-label" htmlFor="share-joining-date">Shareholder Joining Date</label><input id="share-joining-date" type="date" value={formData.joining_date} onChange={(e) => set('joining_date', e.target.value)} className="form-input" /></div>
          {initialData?.is_shareholder && <p className="form-hint" style={{ gridColumn: '1 / -1' }}>Leave share details blank to preserve existing values. Shareholder Number is generated by FPO360.</p>}
        </div>
      )}

      {isSuperAdmin && <div className="form-group"><label className="form-label" htmlFor="farmer-organization">Organization ID <span>*</span></label><input id="farmer-organization" type="number" min="1" value={formData.organization_id} onChange={(e) => set('organization_id', e.target.value)} required className="form-input" /></div>}

      <div className="flex gap-3 pt-4">
        <button type="button" onClick={onCancel} className="btn btn-ghost flex-1">Cancel</button>
        <button type="submit" disabled={loading || loadingVillages} className="btn btn-primary flex-1">{loading ? 'Saving...' : isEdit ? 'Update Farmer' : 'Create Farmer'}</button>
      </div>
    </form>
  );
};
