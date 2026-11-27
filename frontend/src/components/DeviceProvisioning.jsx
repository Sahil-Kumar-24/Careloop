import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { registerPatientDevice, rotatePatientDeviceKey } from '../services/api';

export default function DeviceProvisioning({ patientId }) {
  const [deviceId, setDeviceId] = useState(`ESP32-${patientId}`);
  const [deviceKey, setDeviceKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);
  const [showRotate, setShowRotate] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    setDeviceKey('');
    setCopied(false);
    setShowRotate(false);
    try {
      const result = await registerPatientDevice(patientId, deviceId.trim(), 'ESP32_Watch');
      setDeviceKey(result.api_key);
    } catch (requestError) {
      const message = requestError.message || 'Could not register this device.';
      setError(message);
      setShowRotate(message.toLowerCase().includes('already registered'));
    } finally {
      setBusy(false);
    }
  };

  const rotate = async () => {
    setBusy(true);
    setError('');
    setDeviceKey('');
    setCopied(false);
    try {
      const result = await rotatePatientDeviceKey(patientId, deviceId.trim());
      setDeviceKey(result.api_key);
      setShowRotate(false);
    } catch (requestError) {
      setError(requestError.message || 'Could not rotate the device key.');
    } finally {
      setBusy(false);
    }
  };

  const copyKey = async () => {
    try {
      await navigator.clipboard.writeText(deviceKey);
      setCopied(true);
    } catch {
      setError('Clipboard access is unavailable. Select and copy the key manually.');
    }
  };

  return (
    <main style={{ minHeight: '100vh', background: 'var(--bg-base, #f1f5f9)', padding: '30px 18px' }}>
      <section style={{ maxWidth: 720, margin: '0 auto', background: 'var(--bg-surface, #fff)', border: '1px solid var(--border-subtle, #e2e8f0)', borderRadius: 14, padding: 24, boxShadow: 'var(--shadow-card, 0 8px 24px rgba(15,23,42,.06))' }}>
        <Link to={`/staff/patients/${patientId}`} style={{ color: 'var(--accent-blue, #0284c7)', fontWeight: 700, textDecoration: 'none' }}>← Back to patient chart</Link>
        <div style={{ color: '#0f766e', fontSize: 11, fontWeight: 800, letterSpacing: '0.08em', marginTop: 20, textTransform: 'uppercase' }}>Doctor-only device enrollment</div>
        <h1 style={{ color: 'var(--text-primary, #0f172a)', fontSize: 26, margin: '8px 0' }}>Register an ESP32 device</h1>
        <p style={{ color: 'var(--text-secondary, #475569)', fontSize: 13, lineHeight: 1.6 }}>
          Enrollment stores only a one-way key hash. The device key is shown once here; copy it into a local, ignored firmware secrets header. Raw sensor readings remain separate from Heart_Rate and SpO₂ measurements.
        </p>

        <form onSubmit={submit} style={{ display: 'grid', gap: 12, marginTop: 20 }}>
          <label style={{ color: 'var(--text-secondary, #475569)', fontSize: 12, fontWeight: 700 }}>
            Device ID
            <input
              required
              minLength={1}
              maxLength={60}
              pattern="[A-Za-z0-9][A-Za-z0-9._:-]*"
              value={deviceId}
              onChange={(event) => setDeviceId(event.target.value)}
              style={{ display: 'block', width: '100%', boxSizing: 'border-box', padding: 11, marginTop: 6, border: '1px solid #cbd5e1', borderRadius: 8, background: '#fff', color: '#0f172a' }}
            />
          </label>
          <div style={{ color: 'var(--text-muted, #64748b)', fontSize: 11 }}>The device is linked to synthetic test patient ID {patientId}.</div>
          <button type="submit" disabled={busy || !deviceId.trim()} style={{ justifySelf: 'start', padding: '10px 16px', border: 0, borderRadius: 8, background: '#0f766e', color: '#fff', fontWeight: 800, cursor: busy ? 'wait' : 'pointer' }}>
            {busy ? 'Registering…' : 'Register device'}
          </button>
        </form>

        {showRotate && !deviceKey && (
          <button type="button" disabled={busy} onClick={rotate} style={{ marginTop: 12, padding: '9px 13px', border: '1px solid #d97706', borderRadius: 8, background: '#fff', color: '#92400e', fontWeight: 700, cursor: busy ? 'wait' : 'pointer' }}>
            Rotate key for this existing device
          </button>
        )}

        {error && <div role="alert" style={{ marginTop: 14, padding: 12, borderRadius: 8, background: '#fef2f2', color: '#b91c1c', fontSize: 13 }}>{error}</div>}

        {deviceKey && (
          <div style={{ marginTop: 20, padding: 16, borderRadius: 10, background: '#fffbeb', border: '1px solid #fcd34d' }}>
            <strong style={{ color: '#92400e', fontSize: 13 }}>Copy this device key now. It will not be shown again.</strong>
            <code style={{ display: 'block', overflowWrap: 'anywhere', margin: '12px 0', padding: 12, borderRadius: 7, background: '#fff', color: '#0f172a', userSelect: 'all' }}>{deviceKey}</code>
            <button type="button" onClick={copyKey} style={{ padding: '8px 13px', border: '1px solid #d97706', borderRadius: 7, background: '#fff', color: '#92400e', fontWeight: 700, cursor: 'pointer' }}>
              {copied ? 'Copied' : 'Copy key'}
            </button>
            <p style={{ color: '#92400e', fontSize: 11, lineHeight: 1.5, marginBottom: 0 }}>Do not put this key in screenshots, source control, or a public demo. Rotating it immediately invalidates the previous key.</p>
          </div>
        )}
      </section>
    </main>
  );
}
