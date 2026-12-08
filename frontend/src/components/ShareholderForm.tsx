import React, { useState } from 'react';
import type {
  EligibleFarmer,
  Shareholder,
  ShareholderCreatePayload,
  ShareholderUpdatePayload,
} from '../services/shareholderService';
import { getApiErrorMessage } from '../utils/errors';
import {
  calculateShareCapital,
  formatRupees,
  isPositiveShareValue,
  isPositiveWholeNumber,
} from '../utils/shareholderCapital.js';

interface ShareholderFormProps {
  initialData?: Shareholder | null;
  eligibleFarmers: EligibleFarmer[];
  farmersLoading?: boolean;
  farmersError?: string | null;
  onCreate: (data: ShareholderCreatePayload) => Promise<void>;
  onUpdate: (id: number, data: ShareholderUpdatePayload) => Promise<void>;
  onCancel: () => void;
}

function todayLocalISO(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

export const ShareholderForm: React.FC<ShareholderFormProps> = ({
  initialData,
  eligibleFarmers,
  farmersLoading = false,
  farmersError = null,
  onCreate,
  onUpdate,
  onCancel,
}) => {
  const isEdit = Boolean(initialData?.id);
  const [farmerId, setFarmerId] = useState(initialData ? String(initialData.farmer_id) : '');
  const [certificateNo, setCertificateNo] = useState(initialData?.share_certificate_no ?? '');
  const [shareCount, setShareCount] = useState(initialData ? String(initialData.share_count) : '1');
  const [shareValue, setShareValue] = useState(initialData ? String(initialData.share_value) : '');
  const [joiningDate, setJoiningDate] = useState(
    initialData?.joining_date ? initialData.joining_date.slice(0, 10) : todayLocalISO(),
  );
  const [isActive, setIsActive] = useState(initialData ? initialData.is_active : true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const capital = calculateShareCapital(shareCount, shareValue);

  const validate = (): string | null => {
    if (!isEdit && !farmerId) return 'Select a farmer';
    if (!joiningDate) return 'Joining date is required';
    if (!isPositiveWholeNumber(shareCount)) return 'Share count must be a whole number greater than 0';
    if (!isPositiveShareValue(shareValue)) return 'Share value must be greater than 0 with at most 2 decimals';
    if (capital === null) return 'Total share capital exceeds the supported limit';
    return null;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    const problem = validate();
    if (problem) {
      setError(problem);
      return;
    }
    const common: ShareholderUpdatePayload = {
      share_certificate_no: certificateNo.trim() || null,
      share_count: Number(shareCount.trim()),
      share_value: shareValue.trim(),
      joining_date: joiningDate,
      is_active: isActive,
    };
    setSaving(true);
    try {
      if (isEdit && initialData) {
        await onUpdate(initialData.id, common);
      } else {
        await onCreate({ ...common, farmer_id: Number(farmerId) });
      }
    } catch (err) {
      setError(getApiErrorMessage(err, 'Unable to save shareholder'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5" noValidate>
      {error && <div className="form-error" role="alert">{error}</div>}

      <div className="form-group">
        <label className="form-label" htmlFor="shareholder-farmer">
          Farmer <span className="text-red-500">*</span>
        </label>
        {isEdit && initialData ? (
          <input
            id="shareholder-farmer"
            className="form-input"
            value={[initialData.farmer_name ?? '—', initialData.farmer_mobile ?? '—', initialData.village_name ?? '—'].join(' | ')}
            readOnly
            disabled
          />
        ) : (
          <>
            <select
              id="shareholder-farmer"
              value={farmerId}
              onChange={(e) => setFarmerId(e.target.value)}
              required
              disabled={farmersLoading}
              className="form-select"
            >
              <option value="">
                {farmersLoading
                  ? 'Loading farmers…'
                  : eligibleFarmers.length === 0
                    ? 'No eligible farmers'
                    : 'Select Farmer'}
              </option>
              {eligibleFarmers.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.farmer_name} | {f.mobile_number} | {f.village_name || '—'}
                </option>
              ))}
            </select>
            {farmersError && <div className="form-error" role="alert">{farmersError}</div>}
            {!farmersLoading && !farmersError && eligibleFarmers.length === 0 && (
              <p className="text-sm text-gray-400">
                Only active farmers who are not already shareholders can be registered.
              </p>
            )}
          </>
        )}
      </div>

      <div className="form-grid">
        <div className="form-group">
          <label className="form-label" htmlFor="shareholder-certificate">Share Certificate No</label>
          <input
            id="shareholder-certificate"
            type="text"
            maxLength={100}
            value={certificateNo}
            onChange={(e) => setCertificateNo(e.target.value)}
            className="form-input"
            placeholder="Optional"
          />
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="shareholder-joining-date">
            Joining Date <span className="text-red-500">*</span>
          </label>
          <input
            id="shareholder-joining-date"
            type="date"
            value={joiningDate}
            onChange={(e) => setJoiningDate(e.target.value)}
            required
            className="form-input"
          />
        </div>
      </div>

      <div className="form-grid">
        <div className="form-group">
          <label className="form-label" htmlFor="shareholder-count">
            Share Count <span className="text-red-500">*</span>
          </label>
          <input
            id="shareholder-count"
            type="number"
            min="1"
            step="1"
            inputMode="numeric"
            value={shareCount}
            onChange={(e) => setShareCount(e.target.value)}
            required
            className="form-input"
          />
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="shareholder-value">
            Share Value (₹) <span className="text-red-500">*</span>
          </label>
          <input
            id="shareholder-value"
            type="number"
            min="0.01"
            step="0.01"
            inputMode="decimal"
            value={shareValue}
            onChange={(e) => setShareValue(e.target.value)}
            required
            className="form-input"
          />
        </div>
      </div>

      <div className="form-grid">
        <div className="form-group">
          <label className="form-label" htmlFor="shareholder-capital">Total Share Capital (₹)</label>
          <input
            id="shareholder-capital"
            type="text"
            value={capital === null ? '—' : formatRupees(capital)}
            className="form-input"
            readOnly
            aria-describedby="shareholder-capital-hint"
          />
          <p id="shareholder-capital-hint" className="text-sm text-gray-400">
            Calculated as share count × share value; confirmed by the server on save.
          </p>
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="shareholder-status">
            Status <span className="text-red-500">*</span>
          </label>
          <select
            id="shareholder-status"
            value={isActive ? 'active' : 'inactive'}
            onChange={(e) => setIsActive(e.target.value === 'active')}
            className="form-select"
          >
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>
        </div>
      </div>

      <div className="flex gap-3 pt-4">
        <button type="button" onClick={onCancel} className="btn btn-ghost flex-1">Cancel</button>
        <button
          type="submit"
          disabled={saving || (!isEdit && farmersLoading)}
          className="btn btn-primary flex-1"
        >
          {saving ? 'Saving...' : isEdit ? 'Update Shareholder' : 'Register Shareholder'}
        </button>
      </div>
    </form>
  );
};
