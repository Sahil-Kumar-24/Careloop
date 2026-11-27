import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  getMyRawSensorReadings,
  getStaffPatientRawSensorReadings,
} from '../services/api';

const panelStyle = {
  background: 'var(--bg-surface, #ffffff)',
  border: '1px solid var(--border-subtle, #e2e8f0)',
  borderRadius: 14,
  boxShadow: 'var(--shadow-card, 0 8px 24px rgba(15, 23, 42, 0.06))',
};

const parseUtc = (value) => {
  if (!value) return null;
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
  const source = String(value);
  const date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(source) ? source : `${source}Z`);
  return Number.isNaN(date.getTime()) ? null : date;
};

const formatIst = (value) => {
  const date = parseUtc(value);
  if (!date) return '—';
  const formatted = new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  }).format(date);
  return `${formatted} IST`;
};

const formatTime = (value) => {
  const date = parseUtc(value);
  if (!date) return '—';
  const formatted = new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(date);
  return `${formatted} IST`;
};

const parseStoredWaveform = (value) => {
  if (Array.isArray(value)) return value;
  if (typeof value !== 'string') return [];
  try {
    const parsed = JSON.parse(value);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
};

const qualityLabel = (status) => ({
  No_Contact: 'No finger contact detected',
  Motion_Affected: 'Motion may affect this window; estimates suppressed',
  Poor_Signal: 'Signal did not produce a usable algorithm result',
  Partial_Estimate: 'Only one experimental estimate passed the algorithm checks',
  Estimate_Available: 'Experimental estimates available',
  Invalid: 'Invalid window; experimental estimates suppressed',
}[status] || 'No experimental estimate in this raw sample');

const isValidEstimate = (row, metric) => {
  const field = metric === 'pulse' ? 'experimental_pulse_bpm' : 'experimental_spo2_percent';
  return ['Estimate_Available', 'Partial_Estimate'].includes(row?.ppg_quality_status)
    && row?.[field] !== null
    && row?.[field] !== undefined;
};

const REAL_DEVICE_ID = 'CL-ESP32-DEMO-01';

export default function RawSensorMonitor({ user, patientId = null }) {
  const staffMode = patientId !== null && patientId !== undefined;
  const [readings, setReadings] = useState([]);
  const [latestValidEstimates, setLatestValidEstimates] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [updatedAt, setUpdatedAt] = useState(null);

  const loadReadings = useCallback(async () => {
    try {
      const response = staffMode
        ? await getStaffPatientRawSensorReadings(patientId, 120)
        : await getMyRawSensorReadings(120);
      const deviceReadings = Array.isArray(response.readings)
        ? response.readings.filter((row) => row.device_id === REAL_DEVICE_ID).slice(0, 120)
        : [];
      const persistedEstimates = Array.isArray(response.latest_valid_estimates)
        ? response.latest_valid_estimates.filter((row) => (
          row.device_id === REAL_DEVICE_ID
          && ['pulse', 'spo2'].includes(row.estimate_metric)
          && row.estimate_value !== null
          && row.estimate_value !== undefined
        ))
        : [];
      setReadings(deviceReadings);
      setLatestValidEstimates(persistedEstimates);
      setError('');
      setUpdatedAt(new Date());
    } catch (loadError) {
      setError(loadError.message || 'Could not load raw sensor readings.');
    } finally {
      setLoading(false);
    }
  }, [patientId, staffMode]);

  useEffect(() => {
    loadReadings();
    const timer = window.setInterval(loadReadings, 3000);
    return () => window.clearInterval(timer);
  }, [loadReadings]);

  const newest = readings[0] || null;
  const latestPpgWindow = newest?.ppg_quality_status ? newest : null;
  const latestWaveform = useMemo(() => {
    const stored = parseStoredWaveform(latestPpgWindow?.ppg_waveform_json);
    const sampleRate = Number(latestPpgWindow?.ppg_sample_rate_hz) || 25;
    return stored
      .filter((point) => Array.isArray(point) && point.length === 3)
      .map(([index, ir, red]) => ({ seconds: (Number(index) / sampleRate).toFixed(2), ir: Number(ir), red: Number(red) }));
  }, [latestPpgWindow?.ppg_waveform_json, latestPpgWindow?.ppg_sample_rate_hz]);
  const estimateHistory = useMemo(() => {
    const byReading = new Map();
    readings.forEach((row) => {
      if (row.experimental_pulse_bpm == null && row.experimental_spo2_percent == null) return;
      byReading.set(String(row.raw_reading_id), {
        timestamp: parseUtc(row.measured_at_utc)?.getTime() || 0,
        time: formatTime(row.measured_at_utc),
        pulse: row.experimental_pulse_bpm == null ? null : Number(row.experimental_pulse_bpm),
        spo2: row.experimental_spo2_percent == null ? null : Number(row.experimental_spo2_percent),
      });
    });
    latestValidEstimates.forEach((row) => {
      const key = String(row.raw_reading_id);
      const point = byReading.get(key) || {
        timestamp: parseUtc(row.measured_at_utc)?.getTime() || 0,
        time: formatTime(row.measured_at_utc),
        pulse: null,
        spo2: null,
      };
      if (row.estimate_metric === 'pulse') point.pulse = Number(row.estimate_value);
      if (row.estimate_metric === 'spo2') point.spo2 = Number(row.estimate_value);
      byReading.set(key, point);
    });
    return [...byReading.values()]
      .sort((left, right) => left.timestamp - right.timestamp)
      .map(({ timestamp, ...point }) => point);
  }, [readings, latestValidEstimates]);
  const latestPulseEstimate = latestValidEstimates.find((row) => row.estimate_metric === 'pulse')
    || readings.find((row) => isValidEstimate(row, 'pulse'));
  const latestSpo2Estimate = latestValidEstimates.find((row) => row.estimate_metric === 'spo2')
    || readings.find((row) => isValidEstimate(row, 'spo2'));
  const pulseEstimateValue = latestPulseEstimate?.estimate_value ?? latestPulseEstimate?.experimental_pulse_bpm;
  const spo2EstimateValue = latestSpo2Estimate?.estimate_value ?? latestSpo2Estimate?.experimental_spo2_percent;
  const estimateCaption = (row) => {
    if (!row) return 'No valid experimental estimate has been stored for this device.';
    const measuredAt = parseUtc(row.measured_at_utc);
    const estimateAgeMs = measuredAt ? Date.now() - measuredAt.getTime() : null;
    const freshEstimate = connectionFresh && estimateAgeMs !== null && estimateAgeMs >= 0 && estimateAgeMs <= 20000;
    return `${freshEstimate ? 'Recent valid window' : 'STALE stored estimate'} · measured ${formatIst(row.measured_at_utc)}`;
  };
  const lastReceived = parseUtc(newest?.received_at_utc);
  const receiptAgeMs = lastReceived ? Date.now() - lastReceived.getTime() : null;
  const connectionFresh = receiptAgeMs !== null && receiptAgeMs >= 0 && receiptAgeMs <= 20000;
  const syntheticSource = String(newest?.device_id || '').startsWith('CL-SIM-');

  const chartData = useMemo(
    () => [...readings].reverse().map((row) => ({
      time: formatTime(row.measured_at_utc),
      ir: Number(row.ir_count),
      red: Number(row.red_count),
    })),
    [readings],
  );

  const backLink = staffMode ? `/staff/patients/${patientId}` : '/patient';
  const roleLabel = staffMode ? 'Staff view' : `${user?.name || 'Patient'} · patient view`;

  return (
    <main style={{ minHeight: '100vh', background: 'var(--bg-base, #f1f5f9)', padding: '28px 18px 48px' }}>
      <div style={{ maxWidth: 1180, margin: '0 auto' }}>
        <Link to={backLink} style={{ color: 'var(--accent-blue, #0284c7)', fontWeight: 700, textDecoration: 'none' }}>
          ← Back to {staffMode ? 'patient chart' : 'patient portal'}
        </Link>

        <header style={{ ...panelStyle, marginTop: 16, padding: '24px 26px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 18, flexWrap: 'wrap' }}>
            <div>
              <div style={{ color: '#0f766e', fontWeight: 800, fontSize: 11, letterSpacing: '0.08em', textTransform: 'uppercase' }}>
                REAL ESP32 DEVICE · RAW SENSOR DATA · {roleLabel}
              </div>
              <h1 style={{ color: 'var(--text-primary, #0f172a)', fontSize: 28, margin: '8px 0' }}>Live sensor stream</h1>
              <p style={{ color: 'var(--text-secondary, #475569)', margin: 0, maxWidth: 760, lineHeight: 1.55 }}>
                The cards below show raw MAX30102/MPU6050 values. Algorithm estimates are experimental and not medically validated. Valid estimates may be checked against configured rules and create a clearly sourced, non-diagnostic flag for staff review.
              </p>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '9px 12px', borderRadius: 999, background: connectionFresh ? '#ecfdf5' : '#f8fafc', color: connectionFresh ? '#047857' : '#64748b', fontSize: 12, fontWeight: 800 }}>
              <span aria-hidden="true" style={{ width: 9, height: 9, borderRadius: 99, background: connectionFresh ? '#10b981' : '#94a3b8' }} />
              {syntheticSource ? 'SYNTHETIC SOURCE' : connectionFresh ? 'RECEIVING DATA' : newest ? 'NO RECENT RECEIPT' : 'WAITING FOR DEVICE'}
            </div>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px 22px', marginTop: 18, color: 'var(--text-secondary, #475569)', fontSize: 12 }}>
            <span>Device: <strong style={{ color: 'var(--text-primary, #0f172a)' }}>{REAL_DEVICE_ID}</strong></span>
      <span>Last sample: <strong style={{ color: 'var(--text-primary, #0f172a)' }}>{formatIst(newest?.measured_at_utc)}</strong></span>
      <span>Last server receipt: <strong style={{ color: 'var(--text-primary, #0f172a)' }}>{formatIst(newest?.received_at_utc)}</strong></span>
            <span>Auto-refresh: every 3 seconds</span>
          </div>
          {syntheticSource && (
            <div role="note" style={{ marginTop: 14, borderRadius: 9, padding: '10px 12px', background: '#eff6ff', color: '#1e40af', fontSize: 12, lineHeight: 1.5 }}>
              This stream uses a CL-SIM device identifier and contains synthetic raw counts, not physical sensor data.
            </div>
          )}
        </header>

        {error && (
          <div role="alert" style={{ ...panelStyle, marginTop: 16, padding: 14, color: '#b91c1c', borderColor: '#fecaca' }}>
            {error}
          </div>
        )}

        <section aria-label="Latest raw sensor values" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 14, marginTop: 16 }}>
          {[
            ['MAX30102 IR count', newest?.ir_count, 'raw count'],
            ['MAX30102 RED count', newest?.red_count, 'raw count'],
            ['MPU6050 AX raw', newest?.accel_x_raw, 'sensor count'],
            ['MPU6050 AY raw', newest?.accel_y_raw, 'sensor count'],
            ['MPU6050 AZ raw', newest?.accel_z_raw, 'sensor count'],
          ].map(([label, value, unit]) => (
            <article key={label} style={{ ...panelStyle, padding: 18 }}>
              <div style={{ color: 'var(--text-secondary, #64748b)', fontSize: 12, fontWeight: 700 }}>{label}</div>
              <div style={{ color: 'var(--text-primary, #0f172a)', fontSize: 25, fontWeight: 800, marginTop: 9, fontVariantNumeric: 'tabular-nums' }}>
                {value === null || value === undefined ? '—' : value}
              </div>
      <div style={{ color: 'var(--text-muted, #94a3b8)', fontSize: 11, marginTop: 3 }}>{unit}</div>
            </article>
          ))}
        </section>

        <section aria-label="Experimental waveform estimates" style={{ ...panelStyle, marginTop: 16, padding: 20 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start', flexWrap: 'wrap' }}>
            <div>
              <div style={{ color: '#9a3412', fontWeight: 900, fontSize: 11, letterSpacing: '0.08em', textTransform: 'uppercase' }}>
                Experimental estimates — not medically validated
              </div>
              <h2 style={{ color: 'var(--text-primary, #0f172a)', fontSize: 19, margin: '7px 0' }}>MAX30102 waveform analysis</h2>
              <p style={{ color: 'var(--text-secondary, #475569)', margin: 0, maxWidth: 800, lineHeight: 1.5, fontSize: 13 }}>
                Estimates use a four-second raw IR/RED window. They are experimental, not medical readings, and any configured threshold flags remain informational for staff review.
              </p>
            </div>
            <div style={{ borderRadius: 12, padding: '10px 13px', background: '#fff7ed', color: '#9a3412', fontSize: 12, fontWeight: 800 }}>
              {loading ? 'Loading waveform status…' : !connectionFresh && latestPpgWindow ? 'Device data is stale; current estimates are unavailable' : latestPpgWindow ? qualityLabel(latestPpgWindow.ppg_quality_status) : 'Waiting for a 25 Hz waveform window'}
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 12, marginTop: 16 }}>
            {[
              ['Last valid experimental pulse estimate', pulseEstimateValue, 'BPM · experimental', latestPulseEstimate],
              ['Last valid experimental SpO₂ estimate', spo2EstimateValue, '% · experimental', latestSpo2Estimate],
            ].map(([label, value, unit, estimateRow]) => (
              <article key={label} style={{ border: '1px solid #fed7aa', borderRadius: 12, padding: 14, background: '#fffaf5' }}>
                <div style={{ color: '#7c2d12', fontSize: 12, fontWeight: 700 }}>{label}</div>
                <div style={{ color: '#431407', fontSize: 27, fontWeight: 900, marginTop: 7, fontVariantNumeric: 'tabular-nums' }}>
                  {value === null || value === undefined ? 'Unavailable' : value}
                </div>
                <div style={{ color: '#9a3412', fontSize: 11, marginTop: 3 }}>{unit}</div>
                <div style={{ color: 'var(--text-muted, #64748b)', fontSize: 11, lineHeight: 1.45, marginTop: 8 }}>
                  {estimateCaption(estimateRow)}
                </div>
              </article>
            ))}
            <article style={{ border: '1px solid var(--border-subtle, #e2e8f0)', borderRadius: 12, padding: 14 }}>
              <div style={{ color: 'var(--text-secondary, #64748b)', fontSize: 12, fontWeight: 700 }}>Last window measured</div>
              <div style={{ color: 'var(--text-primary, #0f172a)', fontSize: 14, fontWeight: 800, marginTop: 10 }}>{formatIst(latestPpgWindow?.measured_at_utc)}</div>
              <div style={{ color: 'var(--text-muted, #64748b)', fontSize: 11, marginTop: 7 }}>
                {latestPpgWindow ? `${latestPpgWindow.ppg_sample_count} samples at ${latestPpgWindow.ppg_sample_rate_hz} Hz · ${latestPpgWindow.ppg_algorithm_id}` : 'No waveform window stored yet'}
              </div>
            </article>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: 14, marginTop: 16 }}>
            <div style={{ minWidth: 0 }}>
              <h3 style={{ color: 'var(--text-primary, #0f172a)', fontSize: 15, margin: '0 0 8px' }}>Latest downsampled raw waveform</h3>
              <p style={{ color: 'var(--text-secondary, #64748b)', fontSize: 11, margin: '0 0 6px' }}>Actual IR/RED counts · preview points retained from the 100-sample analysis window</p>
              <div style={{ height: 220 }}>
                {latestWaveform.length ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={latestWaveform}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="seconds" tick={{ fontSize: 10 }} unit="s" />
                      <YAxis tick={{ fontSize: 10 }} width={70} />
                      <Tooltip labelFormatter={(value) => `Window +${value}s`} />
                      <Legend />
                      <Line type="linear" dataKey="ir" name="IR raw count" stroke="#0f766e" dot={false} isAnimationActive={false} />
                      <Line type="linear" dataKey="red" name="RED raw count" stroke="#e11d48" dot={false} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                ) : (
                  <div style={{ height: '100%', display: 'grid', placeItems: 'center', color: 'var(--text-muted, #64748b)', fontSize: 12, textAlign: 'center' }}>
                    {loading ? 'Loading waveform…' : 'No PPG window is stored yet. The current device firmware must be updated and uploaded before this graph can populate.'}
                  </div>
                )}
              </div>
            </div>
            <div style={{ minWidth: 0 }}>
              <h3 style={{ color: 'var(--text-primary, #0f172a)', fontSize: 15, margin: '0 0 8px' }}>Experimental estimate history</h3>
              <p style={{ color: 'var(--text-secondary, #64748b)', fontSize: 11, margin: '0 0 6px' }}>Only algorithm outputs that passed the prototype gates are plotted.</p>
              <div style={{ height: 220 }}>
                {estimateHistory.length ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={estimateHistory}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="time" hide />
                      <YAxis yAxisId="pulse" tick={{ fontSize: 10 }} width={42} />
                      <YAxis yAxisId="spo2" orientation="right" tick={{ fontSize: 10 }} width={42} />
                      <Tooltip />
                      <Legend />
                      <Line yAxisId="pulse" type="monotone" dataKey="pulse" name="Pulse · experimental BPM" stroke="#7c3aed" connectNulls={false} dot={false} isAnimationActive={false} />
                      <Line yAxisId="spo2" type="monotone" dataKey="spo2" name="SpO₂ · experimental %" stroke="#ea580c" connectNulls={false} dot={false} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                ) : (
                  <div style={{ height: '100%', display: 'grid', placeItems: 'center', color: 'var(--text-muted, #64748b)', fontSize: 12, textAlign: 'center' }}>
                    {loading ? 'Loading estimate history…' : 'No valid experimental estimates in the recent history.'}
                  </div>
                )}
              </div>
            </div>
          </div>
          <p style={{ color: 'var(--text-muted, #64748b)', fontSize: 11, margin: '12px 0 0' }}>
            Motion context is a simple raw-axis range heuristic; it is not validated motion compensation. Device last seen: {formatIst(newest?.device_last_seen_at)}.
          </p>
        </section>

        <section style={{ ...panelStyle, marginTop: 16, padding: '20px 18px 12px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap', marginBottom: 8 }}>
            <div>
              <h2 style={{ color: 'var(--text-primary, #0f172a)', fontSize: 17, margin: 0 }}>Optical sensor history</h2>
              <p style={{ color: 'var(--text-secondary, #64748b)', fontSize: 12, margin: '5px 0 0' }}>IR and RED counts only · no conversion to heart rate or oxygen saturation</p>
            </div>
            <div style={{ color: 'var(--text-muted, #64748b)', fontSize: 11, alignSelf: 'center' }}>
              {updatedAt ? `Updated ${formatIst(updatedAt)}` : loading ? 'Loading…' : 'No updates yet'}
            </div>
          </div>
          <div style={{ height: 280, width: '100%' }}>
            {chartData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 12, right: 14, left: 6, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="time" hide />
                  <YAxis tick={{ fontSize: 11 }} width={72} />
                  <Tooltip labelFormatter={(value) => `Sample: ${value}`} />
                  <Legend />
                  <Line type="monotone" dataKey="ir" name="IR raw count" stroke="#0f766e" dot={false} isAnimationActive={false} />
                  <Line type="monotone" dataKey="red" name="RED raw count" stroke="#e11d48" dot={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div style={{ height: '100%', display: 'grid', placeItems: 'center', color: 'var(--text-muted, #64748b)', fontSize: 13 }}>
                {loading ? 'Loading raw device samples…' : `No readings for ${REAL_DEVICE_ID} have arrived yet.`}
              </div>
            )}
          </div>
        </section>

        <section style={{ ...panelStyle, marginTop: 16, padding: '18px 18px 8px' }}>
          <h2 style={{ color: 'var(--text-primary, #0f172a)', fontSize: 17, margin: '0 0 12px' }}>Recent raw sample history</h2>
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', minWidth: 900, borderCollapse: 'collapse', fontSize: 12 }}>
              <thead>
                <tr style={{ color: 'var(--text-secondary, #64748b)', textAlign: 'left' }}>
                  {['Measured (IST)', 'Received (IST)', 'IR count', 'RED count', 'AX raw', 'AY raw', 'AZ raw'].map((heading) => (
                    <th key={heading} style={{ padding: '10px 8px', borderBottom: '1px solid var(--border-subtle, #e2e8f0)' }}>{heading}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {readings.map((row) => (
                  <tr key={row.raw_reading_id}>
                    <td style={{ padding: '10px 8px', borderBottom: '1px solid var(--border-subtle, #f1f5f9)' }}>{formatIst(row.measured_at_utc)}</td>
                    <td style={{ padding: '10px 8px', borderBottom: '1px solid var(--border-subtle, #f1f5f9)' }}>{formatIst(row.received_at_utc)}</td>
                    <td style={{ padding: '10px 8px', fontVariantNumeric: 'tabular-nums' }}>{row.ir_count}</td>
                    <td style={{ padding: '10px 8px', fontVariantNumeric: 'tabular-nums' }}>{row.red_count}</td>
                    <td style={{ padding: '10px 8px', fontVariantNumeric: 'tabular-nums' }}>{row.accel_x_raw}</td>
                    <td style={{ padding: '10px 8px', fontVariantNumeric: 'tabular-nums' }}>{row.accel_y_raw}</td>
                    <td style={{ padding: '10px 8px', fontVariantNumeric: 'tabular-nums' }}>{row.accel_z_raw}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!loading && readings.length === 0 && <p style={{ color: 'var(--text-muted, #64748b)', fontSize: 12, padding: '10px 8px' }}>The first sample from {REAL_DEVICE_ID} will appear here.</p>}
          </div>
        </section>
      </div>
    </main>
  );
}
