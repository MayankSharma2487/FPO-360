import React, { useEffect, useState } from 'react';
import { locationService } from '../services/locationService';
import { getApiErrorMessage } from '../utils/errors';

interface Organization {
  id?: number;
  organization_name: string;
  registration_number: string;
  pan_number?: string | null;
  gst_number?: string | null;
  fssai_number?: string | null;
  state?: string | null;
  district?: string | null;
  state_id?: number | null;
  district_id?: number | null;
  block_id?: number | null;
}

interface OrganizationFormProps {
  initialData?: Partial<Organization>;
  onSubmit: (data: any) => Promise<void>;
  onCancel: () => void;
}

export const OrganizationForm: React.FC<OrganizationFormProps> = ({ initialData, onSubmit, onCancel }) => {
  const [formData, setFormData] = useState({
    organization_name: initialData?.organization_name || '',
    registration_number: initialData?.registration_number || '',
    pan_number: initialData?.pan_number || '',
    gst_number: initialData?.gst_number || '',
    fssai_number: initialData?.fssai_number || '',
  });
  const [states, setStates] = useState<any[]>([]);
  const [districts, setDistricts] = useState<any[]>([]);
  const [blocks, setBlocks] = useState<any[]>([]);
  const [stateId, setStateId] = useState(initialData?.state_id ? String(initialData.state_id) : '');
  const [districtId, setDistrictId] = useState(initialData?.district_id ? String(initialData.district_id) : '');
  const [blockId, setBlockId] = useState(initialData?.block_id ? String(initialData.block_id) : '');
  const [loading, setLoading] = useState(false);
  const [loadingLocations, setLoadingLocations] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const response = await locationService.getStates();
        if (cancelled) return;
        setStates(response.data);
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
      } catch (err) {
        setError(getApiErrorMessage(err, 'Failed to load location masters'));
      } finally {
        if (!cancelled) setLoadingLocations(false);
      }
    };
    load();
    return () => { cancelled = true; };
  }, [initialData]);

  const set = (field: string) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setFormData((current) => ({ ...current, [field]: event.target.value }));

  const changeState = async (value: string) => {
    setStateId(value); setDistrictId(''); setBlockId(''); setDistricts([]); setBlocks([]);
    if (!value) return;
    try { setDistricts((await locationService.getDistricts(Number(value))).data); }
    catch (err) { setError(getApiErrorMessage(err, 'Failed to load districts')); }
  };

  const changeDistrict = async (value: string) => {
    setDistrictId(value); setBlockId(''); setBlocks([]);
    if (!value) return;
    try { setBlocks((await locationService.getBlocks(Number(value))).data); }
    catch (err) { setError(getApiErrorMessage(err, 'Failed to load blocks')); }
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault(); setLoading(true); setError(null);
    const payload: Record<string, unknown> = { ...formData };
    if (stateId) {
      payload.state_id = Number(stateId);
      payload.district_id = districtId ? Number(districtId) : null;
      payload.block_id = blockId ? Number(blockId) : null;
    } else if (!initialData?.id) {
      payload.state = null; payload.district = null;
    }
    try { await onSubmit(payload); }
    catch (err) { setError(getApiErrorMessage(err, 'Failed to save organization')); }
    finally { setLoading(false); }
  };

  return (
    <form onSubmit={handleSubmit} className="form-grid form-grid--single" style={{ gap: '16px' }}>
      {error && <div className="error-banner" role="alert">{error}</div>}
      <div className="form-section-label" style={{ display: 'block', gridColumn: 'unset' }}>Basic Information</div>
      <div className="form-group">
        <label className="form-label">Organization Name <span style={{ color: 'var(--red)' }}>*</span></label>
        <input className="form-input" value={formData.organization_name} onChange={set('organization_name')} required placeholder="e.g. Sahyadri FPO" />
      </div>
      <div className="form-group">
        <label className="form-label">Registration Number <span style={{ color: 'var(--red)' }}>*</span></label>
        <input className="form-input" value={formData.registration_number} onChange={set('registration_number')} required placeholder="CIN / Registration No." />
      </div>
      <div className="form-section-label" style={{ display: 'block', gridColumn: 'unset' }}>Tax &amp; Compliance</div>
      <div className="form-grid" style={{ margin: 0 }}>
        <div className="form-group"><label className="form-label">PAN Number <span className="form-label-optional">(optional)</span></label><input className="form-input" value={formData.pan_number} onChange={set('pan_number')} placeholder="ABCDE1234F" /></div>
        <div className="form-group"><label className="form-label">GST Number <span className="form-label-optional">(optional)</span></label><input className="form-input" value={formData.gst_number} onChange={set('gst_number')} placeholder="27ABCDE1234F1Z5" /></div>
      </div>
      <div className="form-group"><label className="form-label">FSSAI Number <span className="form-label-optional">(optional)</span></label><input className="form-input" value={formData.fssai_number} onChange={set('fssai_number')} placeholder="FSSAI License No." /></div>
      <div className="form-section-label" style={{ display: 'block', gridColumn: 'unset' }}>Geographic Master Location</div>
      {initialData?.state && !initialData.state_id && <p className="form-hint">Recorded location: {initialData.state}{initialData.district ? `, ${initialData.district}` : ''}. It is retained until a verified master location is selected.</p>}
      <div className="form-grid" style={{ margin: 0 }}>
        <div className="form-group"><label className="form-label">State</label><select className="form-select" value={stateId} onChange={(event) => changeState(event.target.value)} disabled={loadingLocations}><option value="">Keep existing recorded location</option>{states.map((item) => <option key={item.id} value={item.id}>{item.state_name}</option>)}</select></div>
        <div className="form-group"><label className="form-label">District</label><select className="form-select" value={districtId} onChange={(event) => changeDistrict(event.target.value)} disabled={!stateId || loadingLocations}><option value="">Select District</option>{districts.map((item) => <option key={item.id} value={item.id}>{item.district_name}</option>)}</select></div>
      </div>
      <div className="form-group"><label className="form-label">Block</label><select className="form-select" value={blockId} onChange={(event) => setBlockId(event.target.value)} disabled={!districtId || loadingLocations}><option value="">Select Block</option>{blocks.map((item) => <option key={item.id} value={item.id}>{item.block_name}</option>)}</select><span className="form-hint">Blocks are listed for the selected District.</span></div>
      <div className="form-actions" style={{ marginTop: '8px' }}>
        <button type="button" className="btn btn-ghost" onClick={onCancel}>Cancel</button>
        <button type="submit" className="btn btn-primary" disabled={loading} style={{ minWidth: '160px' }}>{loading ? 'Saving…' : initialData?.id ? 'Update Organization' : 'Create Organization'}</button>
      </div>
    </form>
  );
};
