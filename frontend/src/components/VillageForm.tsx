import React, { useEffect, useState } from 'react';
import { locationService } from '../services/locationService';
import { getApiErrorMessage } from '../utils/errors';

interface VillageFormProps {
  initialData?: any;
  onSubmit: (data: any) => Promise<void>;
  onCancel: () => void;
  isSuperAdmin: boolean;
  canManageLocations: boolean;
}

export const VillageForm: React.FC<VillageFormProps> = ({ initialData, onSubmit, onCancel, isSuperAdmin, canManageLocations }) => {
  const [states, setStates] = useState<any[]>([]);
  const [districts, setDistricts] = useState<any[]>([]);
  const [blocks, setBlocks] = useState<any[]>([]);
  const [gramPanchayats, setGramPanchayats] = useState<any[]>([]);
  const [formData, setFormData] = useState({
    village_name: initialData?.village_name || '',
    state_id: initialData?.state_id ? String(initialData.state_id) : '',
    district_id: initialData?.district_id ? String(initialData.district_id) : '',
    block_id: initialData?.block_id ? String(initialData.block_id) : '',
    gram_panchayat_id: initialData?.gram_panchayat_id ? String(initialData.gram_panchayat_id) : '',
    pin_code: initialData?.pin_code || '',
    organization_id: initialData?.organization_id ? String(initialData.organization_id) : '',
  });
  const [loading, setLoading] = useState(false);
  const [showGpForm, setShowGpForm] = useState(false);
  const [newGpName, setNewGpName] = useState('');
  const [savingGp, setSavingGp] = useState(false);
  const [loadingLocations, setLoadingLocations] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const loadLocations = async () => {
      try {
        const stateResponse = await locationService.getStates();
        if (cancelled) return;
        setStates(stateResponse.data);
        if (initialData?.state_id) {
          const districtResponse = await locationService.getDistricts(initialData.state_id);
          if (cancelled) return;
          setDistricts(districtResponse.data);
        }
        if (initialData?.district_id) {
          const blockResponse = await locationService.getBlocks(initialData.district_id);
          if (cancelled) return;
          setBlocks(blockResponse.data);
        }
        if (initialData?.block_id) {
          const gpResponse = await locationService.getGramPanchayats(initialData.block_id, isSuperAdmin ? Number(initialData.organization_id) : undefined);
          if (cancelled) return;
          setGramPanchayats(gpResponse.data);
        }
      } catch (err) {
        setError(getApiErrorMessage(err, 'Failed to load location masters'));
      } finally {
        if (!cancelled) setLoadingLocations(false);
      }
    };
    loadLocations();
    return () => { cancelled = true; };
  }, [initialData, isSuperAdmin]);

  const set = (field: string, value: string) => setFormData((current) => ({ ...current, [field]: value }));

  const changeState = async (stateId: string) => {
    setFormData((current) => ({ ...current, state_id: stateId, district_id: '', block_id: '', gram_panchayat_id: '' }));
    setDistricts([]); setBlocks([]); setGramPanchayats([]);
    if (!stateId) return;
    try {
      setDistricts((await locationService.getDistricts(Number(stateId))).data);
    } catch (err) { setError(getApiErrorMessage(err, 'Failed to load districts')); }
  };

  const changeDistrict = async (districtId: string) => {
    setFormData((current) => ({ ...current, district_id: districtId, block_id: '', gram_panchayat_id: '' }));
    setBlocks([]); setGramPanchayats([]);
    if (!districtId) return;
    try {
      setBlocks((await locationService.getBlocks(Number(districtId))).data);
    } catch (err) { setError(getApiErrorMessage(err, 'Failed to load blocks')); }
  };

  const changeBlock = async (blockId: string) => {
    setFormData((current) => ({ ...current, block_id: blockId, gram_panchayat_id: '' }));
    setGramPanchayats([]);
    if (!blockId || (isSuperAdmin && !formData.organization_id)) return;
    try {
      setGramPanchayats((await locationService.getGramPanchayats(Number(blockId), isSuperAdmin ? Number(formData.organization_id) : undefined)).data);
    } catch (err) { setError(getApiErrorMessage(err, 'Failed to load Gram Panchayats')); }
  };

  const changeOrganization = async (organizationId: string) => {
    set('organization_id', organizationId);
    setGramPanchayats([]);
    set('gram_panchayat_id', '');
    if (!formData.block_id || !organizationId) return;
    try {
      setGramPanchayats((await locationService.getGramPanchayats(Number(formData.block_id), Number(organizationId))).data);
    } catch (err) { setError(getApiErrorMessage(err, 'Failed to load organization Gram Panchayats')); }
  };

  const createGramPanchayat = async () => {
    if (!formData.block_id || !newGpName.trim()) return;
    setError(null);
    setSavingGp(true);
    try {
      const response = await locationService.createGramPanchayat(
        Number(formData.block_id), newGpName.trim(),
        isSuperAdmin ? Number(formData.organization_id) : undefined,
      );
      setGramPanchayats((current) => [...current.filter((item) => item.id !== response.data.id), response.data]
        .sort((a, b) => a.gram_panchayat_name.localeCompare(b.gram_panchayat_name)));
      set('gram_panchayat_id', String(response.data.id));
      setNewGpName('');
      setShowGpForm(false);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to create Gram Panchayat'));
    } finally {
      setSavingGp(false);
    }
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const payload: Record<string, unknown> = {
        village_name: formData.village_name.trim(),
        state_id: Number(formData.state_id),
        district_id: Number(formData.district_id),
        block_id: Number(formData.block_id),
        gram_panchayat_id: Number(formData.gram_panchayat_id),
        pin_code: formData.pin_code,
      };
      if (isSuperAdmin && formData.organization_id) payload.organization_id = Number(formData.organization_id);
      await onSubmit(payload);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to save village'));
    } finally {
      setLoading(false);
    }
  };

  const noBlockData = !loadingLocations && formData.district_id && blocks.length === 0;
  const noGpData = !loadingLocations && formData.block_id && (!isSuperAdmin || formData.organization_id) && gramPanchayats.length === 0;

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      {error && <div className="error-banner" role="alert">{error}</div>}
      {initialData && (!initialData.state_id || !initialData.district_id || !initialData.block_id || !initialData.gram_panchayat_id) && (
        <div className="form-hint" role="note">
          Legacy location labels are preserved as recorded. This village has not been mapped to verified location masters. Select an authoritative hierarchy before editing it.
          <br />Recorded values: {initialData.state}, {initialData.district}, {initialData.block || 'Block not recorded'}.
        </div>
      )}
      <div className="form-group">
        <label className="form-label" htmlFor="village-name">Village Name <span>*</span></label>
        <input id="village-name" value={formData.village_name} onChange={(e) => set('village_name', e.target.value)} required minLength={2} maxLength={150} className="form-input" />
      </div>
      {isSuperAdmin && <div className="form-group"><label className="form-label" htmlFor="village-org">Organization ID <span>*</span></label><input id="village-org" type="number" min="1" value={formData.organization_id} onChange={(e) => changeOrganization(e.target.value)} required className="form-input" /></div>}

      <div className="form-grid">
        <div className="form-group">
          <label className="form-label" htmlFor="village-state">State <span>*</span></label>
          <select id="village-state" value={formData.state_id} onChange={(e) => changeState(e.target.value)} required disabled={loadingLocations} className="form-select">
            <option value="">Select State</option>{states.map((state) => <option key={state.id} value={state.id}>{state.state_name}</option>)}
          </select>
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="village-district">District <span>*</span></label>
          <select id="village-district" value={formData.district_id} onChange={(e) => changeDistrict(e.target.value)} required disabled={!formData.state_id || loadingLocations} className="form-select">
            <option value="">Select District</option>{districts.map((district) => <option key={district.id} value={district.id}>{district.district_name}</option>)}
          </select>
        </div>
      </div>

      <div className="form-grid">
        <div className="form-group">
          <label className="form-label" htmlFor="village-block">Block / Tehsil <span>*</span></label>
          <select id="village-block" value={formData.block_id} onChange={(e) => changeBlock(e.target.value)} required disabled={!formData.district_id || loadingLocations} className="form-select">
            <option value="">Select Block / Tehsil</option>{blocks.map((block) => <option key={block.id} value={block.id}>{block.block_name}</option>)}
          </select>
          {noBlockData && <span className="form-hint">No Block records are configured. An authorized location-master operator must load verified Block data before village registration is available.</span>}
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="village-gp">Gram Panchayat <span>*</span></label>
          <select id="village-gp" value={formData.gram_panchayat_id} onChange={(e) => set('gram_panchayat_id', e.target.value)} required disabled={!formData.block_id || (isSuperAdmin && !formData.organization_id) || loadingLocations} className="form-select">
            <option value="">Select Gram Panchayat</option>{gramPanchayats.map((gp) => <option key={gp.id} value={gp.id}>{gp.gram_panchayat_name}</option>)}
          </select>
          {isSuperAdmin && !formData.organization_id && formData.block_id && <span className="form-hint">Select the organization before loading or creating its Gram Panchayats.</span>}
          {noGpData && <span className="form-hint">No Gram Panchayat exists for this Block in this organization yet.</span>}
          {canManageLocations && formData.block_id && <button type="button" className="btn btn-secondary mt-2" onClick={() => setShowGpForm((visible) => !visible)}>+ Add Gram Panchayat</button>}
          {showGpForm && <div className="form-grid mt-2">
            <div className="form-group"><label className="form-label" htmlFor="new-gp-name">Gram Panchayat Name <span>*</span></label><input id="new-gp-name" value={newGpName} onChange={(event) => setNewGpName(event.target.value)} required minLength={2} maxLength={150} className="form-input" /></div>
            <div className="flex items-end gap-2"><button type="button" className="btn btn-primary" onClick={createGramPanchayat} disabled={savingGp || newGpName.trim().length < 2}>{savingGp ? 'Saving...' : 'Save GP'}</button><button type="button" className="btn btn-ghost" onClick={() => setShowGpForm(false)}>Cancel</button></div>
          </div>}
        </div>
      </div>

      <div className="form-group">
        <label className="form-label" htmlFor="village-pin">PIN Code <span>*</span></label>
        <input id="village-pin" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={formData.pin_code} onChange={(e) => set('pin_code', e.target.value)} required className="form-input" />
      </div>
      <div className="flex gap-3 pt-4">
        <button type="button" onClick={onCancel} className="btn btn-ghost flex-1">Cancel</button>
        <button type="submit" disabled={loading || loadingLocations || blocks.length === 0 || gramPanchayats.length === 0 || showGpForm} className="btn btn-primary flex-1">{loading ? 'Saving...' : initialData?.id ? 'Update Village' : 'Create Village'}</button>
      </div>
    </form>
  );
};
