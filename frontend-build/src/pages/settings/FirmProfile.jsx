import { useEffect, useMemo, useState } from 'react';
import { Save, Info, Building2, Image as ImageIcon } from 'lucide-react';
import { settingsApi } from '../../api';
import { formatDateTime, getErrorMessage } from '../../utils';
import toast from 'react-hot-toast';

const PAN_RE = /^[A-Z]{5}[0-9]{4}[A-Z]$/;
const GSTIN_RE = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]$/;
const FRN_RE = /^\d{6}[A-Za-z]$/;
const ALLOWED_TYPES = ['image/png', 'image/jpeg', 'image/svg+xml', 'image/webp'];
const MAX_LOGO_SIZE = 2_000_000;

export default function FirmProfile() {
  const [form, setForm] = useState(null);
  const [saved, setSaved] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    settingsApi.firmProfile()
      .then((response) => {
        const data = response.data || {};
        const normalized = {
          ...data,
          partners: data.partners || [],
          signatories: data.signatories || [],
          logo_data_url: data.logo_data_url || null,
          logo_name: data.logo_name || null,
          logo_mime_type: data.logo_mime_type || null,
          logo_size_bytes: data.logo_size_bytes || null,
        };
        setForm(normalized);
        setSaved(normalized);
      })
      .catch((err) => toast.error(getErrorMessage(err)))
      .finally(() => setLoading(false));
  }, []);

  const dirty = useMemo(() => JSON.stringify(form || {}) !== JSON.stringify(saved || {}), [form, saved]);

  useEffect(() => {
    const onBeforeUnload = (event) => {
      if (!dirty) return;
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [dirty]);

  const validation = useMemo(() => {
    const errors = {};
    if (!form) return errors;
    if (!form.firm_name?.trim()) errors.firm_name = 'Firm name is required.';
    if (form.frn && !FRN_RE.test(form.frn.trim())) errors.frn = 'FRN must be 6 digits and 1 letter (e.g., 123456W).';
    if (form.pan && !PAN_RE.test(form.pan.trim().toUpperCase())) errors.pan = 'PAN format is invalid.';
    if (form.gstin && !GSTIN_RE.test(form.gstin.trim().toUpperCase())) errors.gstin = 'GSTIN format is invalid.';
    if (form.contact_email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.contact_email.trim())) errors.contact_email = 'Enter a valid email.';
    if (form.logo_size_bytes && form.logo_size_bytes > MAX_LOGO_SIZE) errors.logo = 'Logo must be 2 MB or less.';
    if (form.logo_mime_type && !ALLOWED_TYPES.includes(form.logo_mime_type)) errors.logo = 'Logo must be PNG, JPEG, SVG, or WEBP.';
    return errors;
  }, [form]);

  const save = async (e) => {
    e.preventDefault();
    if (!form) return;
    if (Object.keys(validation).length > 0) {
      toast.error('Please resolve validation errors before saving.');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        ...form,
        frn: form.frn?.trim()?.toUpperCase() || null,
        pan: form.pan?.trim()?.toUpperCase() || null,
        gstin: form.gstin?.trim()?.toUpperCase() || null,
        contact_email: form.contact_email?.trim()?.toLowerCase() || null,
        partners: (form.partners || []).map((item) => item.trim()).filter(Boolean),
        signatories: (form.signatories || []).map((item) => item.trim()).filter(Boolean),
      };
      const response = await settingsApi.updateFirmProfile(payload);
      setForm(response.data.data);
      setSaved(response.data.data);
      toast.success(response.data.message || 'Firm profile saved');
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const setField = (key, value) => setForm((prev) => ({ ...prev, [key]: value }));

  const onLogo = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!ALLOWED_TYPES.includes(file.type)) {
      toast.error('Logo must be PNG, JPEG, SVG, or WEBP.');
      return;
    }
    if (file.size > MAX_LOGO_SIZE) {
      toast.error('Logo must be 2 MB or less.');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setForm((prev) => ({
        ...prev,
        logo_data_url: String(reader.result || ''),
        logo_name: file.name,
        logo_mime_type: file.type,
        logo_size_bytes: file.size,
      }));
    };
    reader.readAsDataURL(file);
  };

  if (loading || !form) {
    return (
      <div className="settings-section">
        <header className="section-head"><h1>Firm profile</h1></header>
        <div className="card"><div className="card-body" style={{ color: 'var(--text-muted)' }}>Loading firm profile...</div></div>
      </div>
    );
  }

  return (
    <div className="settings-section">
      <header className="section-head">
        <h1>Firm profile</h1>
        <p>Your practice’s identity. Appears on reports, archives and client-facing documents.</p>
      </header>

      <form className="card" onSubmit={save}>
        <div className="card-header"><div className="card-title">Practice details</div></div>
        <div className="card-body form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="fp-name">Firm name</label>
            <input id="fp-name" className="input" value={form.firm_name || ''}
              onChange={(e) => setField('firm_name', e.target.value)} />
            {validation.firm_name && <div className="field-help is-error">{validation.firm_name}</div>}
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="fp-frn">ICAI Firm Registration No. (FRN)</label>
            <input id="fp-frn" className="input" placeholder="e.g. 123456W"
              value={form.frn || ''} onChange={(e) => setField('frn', e.target.value)} />
            {validation.frn && <div className="field-help is-error">{validation.frn}</div>}
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="fp-pan">PAN</label>
            <input id="fp-pan" className="input" placeholder="ABCDE1234F"
              value={form.pan || ''} onChange={(e) => setField('pan', e.target.value.toUpperCase())} />
            {validation.pan && <div className="field-help is-error">{validation.pan}</div>}
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="fp-gstin">GSTIN</label>
            <input id="fp-gstin" className="input" placeholder="27ABCDE1234F1Z5"
              value={form.gstin || ''} onChange={(e) => setField('gstin', e.target.value.toUpperCase())} />
            {validation.gstin && <div className="field-help is-error">{validation.gstin}</div>}
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="fp-email">Contact email</label>
            <input id="fp-email" className="input" placeholder="office@firm.com"
              value={form.contact_email || ''} onChange={(e) => setField('contact_email', e.target.value)} />
            {validation.contact_email && <div className="field-help is-error">{validation.contact_email}</div>}
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="fp-phone">Phone</label>
            <input id="fp-phone" className="input" placeholder="+91…"
              value={form.phone || ''} onChange={(e) => setField('phone', e.target.value)} />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="fp-fy">FY start month</label>
            <select id="fp-fy" className="select" value={form.fy_start_month || 4} onChange={(e) => setField('fy_start_month', Number(e.target.value))}>
              {['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'].map((name, idx) => (
                <option key={name} value={idx + 1}>{name}</option>
              ))}
            </select>
          </div>
          <div className="form-group form-group-wide">
            <label className="form-label" htmlFor="fp-addr">Registered address</label>
            <textarea id="fp-addr" className="textarea" rows={2} value={form.address || ''}
              onChange={(e) => setField('address', e.target.value)} />
          </div>
          <div className="form-group form-group-wide">
            <label className="form-label" htmlFor="fp-partners">Partners / signatories</label>
            <input
              id="fp-partners"
              className="input"
              placeholder="Comma separated names"
              value={(form.partners || []).join(', ')}
              onChange={(e) => setField('partners', e.target.value.split(',').map((item) => item.trim()).filter(Boolean))}
            />
          </div>
          <div className="form-group form-group-wide">
            <label className="form-label" htmlFor="fp-sign">Report signatories</label>
            <input
              id="fp-sign"
              className="input"
              placeholder="Comma separated names"
              value={(form.signatories || []).join(', ')}
              onChange={(e) => setField('signatories', e.target.value.split(',').map((item) => item.trim()).filter(Boolean))}
            />
          </div>
          <div className="form-group form-group-wide">
            <label className="form-label" htmlFor="fp-letterhead">Letterhead note</label>
            <textarea id="fp-letterhead" className="textarea" rows={2} value={form.letterhead_note || ''}
              onChange={(e) => setField('letterhead_note', e.target.value)} />
          </div>
          <div className="form-group form-group-wide">
            <label className="form-label" htmlFor="fp-logo">Firm logo</label>
            <input id="fp-logo" type="file" className="input" accept=".png,.jpg,.jpeg,.svg,.webp,image/png,image/jpeg,image/svg+xml,image/webp" onChange={onLogo} />
            <div className="field-help">PNG, JPEG, SVG, or WEBP up to 2 MB.</div>
            {validation.logo && <div className="field-help is-error">{validation.logo}</div>}
          </div>
        </div>
        <div className="card-foot">
          <span className="muted-note"><Info size={13} /> Changes are audit logged. Unsaved changes will warn before close.</span>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            {saved?.last_saved_by && <span className="muted-note">Last saved by {saved.last_saved_by}{saved.last_saved_at ? ` on ${formatDateTime(saved.last_saved_at)}` : ''}</span>}
            <button className="btn btn-primary btn-sm" type="submit" disabled={saving || !dirty}><Save size={14} /> {saving ? 'Saving...' : 'Save'}</button>
          </div>
        </div>
      </form>

      <div className="card">
        <div className="card-header"><div className="card-title"><Building2 size={15} /> Letterhead preview</div></div>
        <div className="card-body" style={{ display: 'grid', gap: 10 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            {form.logo_data_url
              ? <img src={form.logo_data_url} alt="Firm logo" style={{ width: 54, height: 54, objectFit: 'contain', border: '1px solid var(--border)', borderRadius: 'var(--r-sm)', padding: 4 }} />
              : <span className="mini-mark"><ImageIcon size={16} /></span>}
            <div>
              <strong>{form.firm_name || 'Firm name'}</strong>
              <div className="field-help">{form.address || 'Registered address appears here'}</div>
              <div className="field-help">{form.contact_email || 'office@firm.com'} {form.phone ? `· ${form.phone}` : ''}</div>
            </div>
          </div>
          <div className="field-help">{form.letterhead_note || 'Letterhead note appears here in reports.'}</div>
        </div>
      </div>

      <div className="card">
        <div className="card-header"><div className="card-title">Deployment</div></div>
        <div className="card-body deploy-grid">
          <div className="deploy-item"><span>Install type</span><strong>On-premise · single firm</strong></div>
          <div className="deploy-item"><span>Data residency</span><strong>Firm-controlled</strong></div>
          <div className="deploy-item"><span>Edition</span><strong>Specentra AMS</strong></div>
        </div>
      </div>
    </div>
  );
}
