import React, { useReducer, useState } from 'react';

const SCENARIOS = {
  normal: {
    label: 'Normal sample', connected: true, finger: true, quality: 'Good',
    heartRate: 76, spo2: 97, ir: 82400, red: 76800, ax: 140, ay: -90, az: 16080,
  },
  lowHeartRate: {
    label: 'Low heart-rate sample', connected: true, finger: true, quality: 'Good',
    heartRate: 48, spo2: 97, ir: 81900, red: 76500, ax: 180, ay: -100, az: 16050,
  },
  highHeartRate: {
    label: 'High heart-rate sample', connected: true, finger: true, quality: 'Good',
    heartRate: 128, spo2: 96, ir: 83000, red: 77200, ax: 240, ay: -130, az: 16120,
  },
  lowSpo2: {
    label: 'Low SpO2 sample', connected: true, finger: true, quality: 'Good',
    heartRate: 78, spo2: 89, ir: 82100, red: 76900, ax: 120, ay: -80, az: 16090,
  },
  noFinger: {
    label: 'No finger detected', connected: true, finger: false, quality: 'No contact',
    heartRate: null, spo2: null, ir: 3400, red: 2800, ax: 100, ay: 80, az: 16000,
  },
  disconnected: {
    label: 'Device disconnected', connected: false, finger: null, quality: 'Unavailable',
    heartRate: null, spo2: null, ir: null, red: null, ax: null, ay: null, az: null,
  },
  invalid: {
    label: 'Invalid sample rejected', connected: true, finger: true, quality: 'Invalid',
    heartRate: 310, spo2: 105, ir: 81200, red: 77100, ax: 100, ay: -90, az: 16010,
  },
};

const INITIAL_THRESHOLDS = { lowHeartRate: '55', highHeartRate: '110', lowSpo2: '92' };
const CARD = {
  background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 14,
  boxShadow: '0 4px 12px rgba(15, 23, 42, 0.05)',
};

function getThresholdError(values) {
  const lowHeartRate = Number(values.lowHeartRate);
  const highHeartRate = Number(values.highHeartRate);
  const lowSpo2 = Number(values.lowSpo2);
  if (!Number.isFinite(lowHeartRate) || !Number.isFinite(highHeartRate) || !Number.isFinite(lowSpo2)) {
    return 'Enter a number for each demo limit.';
  }
  if (lowHeartRate < 20 || lowHeartRate > 250 || highHeartRate < 20 || highHeartRate > 250) {
    return 'Heart-rate demo limits must be between 20 and 250.';
  }
  if (lowHeartRate >= highHeartRate) return 'The low heart-rate limit must be lower than the high limit.';
  if (lowSpo2 < 50 || lowSpo2 > 100) return 'The SpO2 demo limit must be between 50 and 100.';
  return '';
}

function assessScenario(scenarioKey, thresholds) {
  const scenario = SCENARIOS[scenarioKey];
  const thresholdError = getThresholdError(thresholds);
  const base = {
    ...scenario,
    heartRate: null,
    spo2: null,
    alerts: [],
    thresholdError,
  };

  if (!scenario.connected) return { ...base, stateLabel: 'DEVICE DISCONNECTED' };
  if (!scenario.finger) return { ...base, stateLabel: 'NO FINGER DETECTED' };
  if (scenario.quality !== 'Good' || scenario.heartRate < 20 || scenario.heartRate > 250
      || scenario.spo2 < 50 || scenario.spo2 > 100) {
    return { ...base, stateLabel: 'INVALID / UNUSABLE SAMPLE' };
  }

  const alerts = [];
  if (!thresholdError) {
    const lowHeartRate = Number(thresholds.lowHeartRate);
    const highHeartRate = Number(thresholds.highHeartRate);
    const lowSpo2 = Number(thresholds.lowSpo2);
    if (scenario.heartRate < lowHeartRate) {
      alerts.push({ key: 'lowHeartRate', label: 'LOW HEART RATE', value: scenario.heartRate, limit: lowHeartRate, unit: 'bpm', demoSeverity: 'DEMO REVIEW' });
    }
    if (scenario.heartRate > highHeartRate) {
      alerts.push({ key: 'highHeartRate', label: 'HIGH HEART RATE', value: scenario.heartRate, limit: highHeartRate, unit: 'bpm', demoSeverity: 'DEMO REVIEW' });
    }
    if (scenario.spo2 < lowSpo2) {
      alerts.push({ key: 'lowSpo2', label: 'LOW SpO2', value: scenario.spo2, limit: lowSpo2, unit: '%', demoSeverity: 'DEMO REVIEW' });
    }
  }

  return {
    ...base,
    heartRate: scenario.heartRate,
    spo2: scenario.spo2,
    alerts,
    stateLabel: alerts.length ? 'DEMO THRESHOLD CONDITION' : 'NORMAL DEMO SAMPLE',
  };
}

function updateScenario(state, scenarioKey, thresholds, timestamp) {
  const assessment = assessScenario(scenarioKey, thresholds);
  const previousByKey = new Map(state.activeAlerts.map((alert) => [alert.key, alert]));
  const nextByKey = new Map(assessment.alerts.map((alert) => [alert.key, alert]));
  const events = [];

  assessment.alerts.forEach((alert) => {
    if (!previousByKey.has(alert.key)) {
      events.push({
        id: `${timestamp}-started-${alert.key}`,
        timestamp,
        event: 'DEMO ALERT STARTED',
        ...alert,
      });
    }
  });
  state.activeAlerts.forEach((alert) => {
    if (!nextByKey.has(alert.key)) {
      events.push({
        id: `${timestamp}-recovered-${alert.key}`,
        timestamp,
        event: 'DEMO CONDITION RECOVERED',
        ...alert,
      });
    }
  });

  const sample = {
    id: `${timestamp}-${scenarioKey}-${state.samples.length}`,
    timestamp,
    label: SCENARIOS[scenarioKey].label,
    state: assessment.stateLabel,
    heartRate: assessment.heartRate,
    spo2: assessment.spo2,
  };

  return {
    scenarioKey,
    thresholds,
    activeAlerts: assessment.alerts,
    samples: [sample, ...state.samples].slice(0, 12),
    events: [...events, ...state.events].slice(0, 20),
  };
}

function createInitialState() {
  return updateScenario({ activeAlerts: [], samples: [], events: [] }, 'normal', INITIAL_THRESHOLDS, new Date().toLocaleString());
}

function reducer(state, action) {
  if (action.type === 'scenario') return updateScenario(state, action.scenarioKey, state.thresholds, action.timestamp);
  if (action.type === 'thresholds') return updateScenario(state, state.scenarioKey, action.thresholds, action.timestamp);
  if (action.type === 'clear-history') return { ...state, events: [], samples: [] };
  return state;
}

function Badge({ children, tone = 'blue' }) {
  const palette = tone === 'green'
    ? { background: '#ecfdf5', border: '#a7f3d0', color: '#047857' }
    : tone === 'amber'
      ? { background: '#fffbeb', border: '#fcd34d', color: '#92400e' }
      : { background: '#eff6ff', border: '#bfdbfe', color: '#1d4ed8' };
  return <span style={{ display: 'inline-flex', border: `1px solid ${palette.border}`, borderRadius: 999, padding: '6px 10px', background: palette.background, color: palette.color, fontSize: 10, fontWeight: 800, letterSpacing: '0.06em' }}>{children}</span>;
}

function Metric({ label, value, unit }) {
  return (
    <article style={{ ...CARD, padding: 17 }}>
      <div style={{ color: '#64748b', fontSize: 12, fontWeight: 700 }}>{label}</div>
      <div style={{ marginTop: 10, color: '#0f172a', fontSize: 27, fontWeight: 800, fontVariantNumeric: 'tabular-nums' }}>
        {value === null || value === undefined ? 'Unavailable' : value} {value === null || value === undefined ? '' : unit}
      </div>
      <div style={{ marginTop: 7 }}><Badge>SIMULATED ONLY</Badge></div>
    </article>
  );
}

export default function DemoVitalsLab() {
  const [state, dispatch] = useReducer(reducer, undefined, createInitialState);
  const [draftThresholds, setDraftThresholds] = useState(INITIAL_THRESHOLDS);
  const thresholdError = getThresholdError(draftThresholds);
  const current = assessScenario(state.scenarioKey, state.thresholds);
  const timestamp = () => new Date().toLocaleString();

  const chooseScenario = (scenarioKey) => dispatch({ type: 'scenario', scenarioKey, timestamp: timestamp() });
  const applyThresholds = (event) => {
    event.preventDefault();
    if (!thresholdError) dispatch({ type: 'thresholds', thresholds: draftThresholds, timestamp: timestamp() });
  };
  const inputStyle = { width: '100%', boxSizing: 'border-box', border: '1px solid #cbd5e1', borderRadius: 8, padding: '10px 11px', color: '#0f172a', fontSize: 14 };
  const buttonStyle = (selected = false) => ({ border: `1px solid ${selected ? '#0f766e' : '#cbd5e1'}`, borderRadius: 9, padding: '10px 12px', background: selected ? '#f0fdfa' : '#ffffff', color: selected ? '#115e59' : '#334155', fontSize: 12, fontWeight: 700, cursor: 'pointer' });

  return (
    <main style={{ minHeight: '100vh', padding: '24px 18px 48px', background: 'var(--bg-base, #f8fafc)', color: '#0f172a', fontFamily: 'var(--font-sans, sans-serif)' }}>
      <div style={{ maxWidth: 1180, margin: '0 auto' }}>
        <nav aria-label="Demo navigation" style={{ display: 'flex', flexWrap: 'wrap', gap: 14, marginBottom: 20 }}>
          <a href="/demo" style={{ color: '#0f766e', fontSize: 13, fontWeight: 700 }}>← Demo home</a>
          <a href="/iot-monitoring" style={{ color: '#0f766e', fontSize: 13, fontWeight: 700 }}>Open real-device page</a>
          <a href="/" style={{ color: '#475569', fontSize: 13, fontWeight: 700 }}>CareLoop home</a>
        </nav>

        <header style={{ ...CARD, padding: '22px clamp(18px, 3vw, 30px)', marginBottom: 16 }}>
          <Badge>DEMO MODE · SYNTHETIC SENSOR SCENARIOS</Badge>
          <h1 style={{ margin: '13px 0 8px', fontSize: 'clamp(26px, 4vw, 36px)', letterSpacing: '-0.03em' }}>CareLoop Sensor Scenario Lab</h1>
          <p style={{ margin: 0, maxWidth: 850, color: '#475569', fontSize: 14, lineHeight: 1.65 }}>
            This isolated presentation tool uses browser-only examples. The values and configurable limits are illustrative, are not clinical standards, and are never sent to the backend or database.
          </p>
        </header>

        <section aria-label="Scenario controls" style={{ ...CARD, padding: 18, marginBottom: 16 }}>
          <h2 style={{ margin: '0 0 12px', fontSize: 17 }}>Choose a sample condition</h2>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {[
              ['normal', 'Normal sample'],
              ['lowHeartRate', 'Low heart rate'],
              ['highHeartRate', 'High heart rate'],
              ['lowSpo2', 'Low SpO2'],
              ['noFinger', 'No finger detected'],
              ['disconnected', 'Device disconnected'],
              ['invalid', 'Invalid readings'],
            ].map(([key, label]) => (
              <button key={key} type="button" aria-pressed={state.scenarioKey === key} style={buttonStyle(state.scenarioKey === key)} onClick={() => chooseScenario(key)}>{label}</button>
            ))}
            <button type="button" style={buttonStyle(false)} onClick={() => chooseScenario('normal')}>Recover to normal</button>
          </div>
        </section>

        <section aria-label="Configurable demonstration limits" style={{ ...CARD, padding: 18, marginBottom: 16 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
            <div>
              <h2 style={{ margin: 0, fontSize: 17 }}>Demo-only threshold settings</h2>
              <p style={{ margin: '5px 0 0', color: '#64748b', fontSize: 12 }}>Example limits only; not medical guidance or patient-specific clinical rules.</p>
            </div>
            <Badge tone="amber">NOT CLINICAL STANDARDS</Badge>
          </div>
          <form onSubmit={applyThresholds} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12, marginTop: 15 }}>
            <label style={{ color: '#334155', fontSize: 12, fontWeight: 700 }}>Low heart-rate example (bpm)
              <input aria-label="Low heart-rate example threshold" type="number" min="20" max="250" value={draftThresholds.lowHeartRate} onChange={(event) => setDraftThresholds({ ...draftThresholds, lowHeartRate: event.target.value })} style={inputStyle} />
            </label>
            <label style={{ color: '#334155', fontSize: 12, fontWeight: 700 }}>High heart-rate example (bpm)
              <input aria-label="High heart-rate example threshold" type="number" min="20" max="250" value={draftThresholds.highHeartRate} onChange={(event) => setDraftThresholds({ ...draftThresholds, highHeartRate: event.target.value })} style={inputStyle} />
            </label>
            <label style={{ color: '#334155', fontSize: 12, fontWeight: 700 }}>Low SpO2 example (%)
              <input aria-label="Low SpO2 example threshold" type="number" min="50" max="100" value={draftThresholds.lowSpo2} onChange={(event) => setDraftThresholds({ ...draftThresholds, lowSpo2: event.target.value })} style={inputStyle} />
            </label>
            <div style={{ display: 'flex', alignItems: 'end' }}>
              <button type="submit" disabled={Boolean(thresholdError)} style={{ ...buttonStyle(false), width: '100%', background: thresholdError ? '#f1f5f9' : '#0f172a', color: thresholdError ? '#94a3b8' : '#ffffff', borderColor: thresholdError ? '#cbd5e1' : '#0f172a', cursor: thresholdError ? 'not-allowed' : 'pointer' }}>Apply demo limits</button>
            </div>
          </form>
          {thresholdError && <div role="alert" style={{ marginTop: 9, color: '#b91c1c', fontSize: 12 }}>{thresholdError}</div>}
        </section>

        <section aria-label="Current simulated status" style={{ ...CARD, padding: 18, marginBottom: 16 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap', alignItems: 'center', marginBottom: 14 }}>
            <h2 style={{ margin: 0, fontSize: 17 }}>Current sample</h2>
            <Badge tone={current.stateLabel === 'NORMAL DEMO SAMPLE' ? 'green' : 'amber'}>{current.stateLabel}</Badge>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 12 }}>
            <Metric label="Heart rate · experimental demo" value={current.heartRate} unit="bpm" />
            <Metric label="SpO2 · experimental demo" value={current.spo2} unit="%" />
            <Metric label="Contact" value={current.finger === null ? 'Unavailable' : current.finger ? 'Detected · demo' : 'No finger · demo'} unit="" />
            <Metric label="Connection" value={current.connected ? 'Connected · demo' : 'Disconnected · demo'} unit="" />
            <Metric label="Sensor quality" value={current.quality} unit="" />
            <Metric label="Synthetic motion AX / AY / AZ" value={current.ax === null ? null : `${current.ax} / ${current.ay} / ${current.az}`} unit="counts" />
          </div>
          {state.scenarioKey === 'invalid' && <p role="status" style={{ margin: '12px 0 0', color: '#92400e', fontSize: 12 }}>The invalid sample was rejected; no BPM, SpO2, or alert is emitted from it.</p>}
          {current.stateLabel === 'NO FINGER DETECTED' && <p role="status" style={{ margin: '12px 0 0', color: '#92400e', fontSize: 12 }}>No vital estimate is shown and no threshold alert is evaluated without contact.</p>}
          {current.stateLabel === 'DEVICE DISCONNECTED' && <p role="status" style={{ margin: '12px 0 0', color: '#92400e', fontSize: 12 }}>Measurements are unavailable while the sample device is disconnected.</p>}
        </section>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 340px), 1fr))', gap: 16 }}>
          <section aria-label="Demo threshold alerts" style={{ ...CARD, padding: 18 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, alignItems: 'center' }}>
              <h2 style={{ margin: 0, fontSize: 17 }}>Active demo alerts</h2><Badge tone={state.activeAlerts.length ? 'amber' : 'green'}>{state.activeAlerts.length} ACTIVE</Badge>
            </div>
            {state.activeAlerts.length ? state.activeAlerts.map((alert) => (
              <article key={alert.key} style={{ marginTop: 12, border: '1px solid #fcd34d', borderLeft: '4px solid #d97706', borderRadius: 10, background: '#fffbeb', padding: 13 }}>
                <strong style={{ display: 'block', color: '#92400e', fontSize: 13 }}>{alert.label}</strong>
                <span style={{ display: 'block', marginTop: 5, color: '#78350f', fontSize: 12 }}>Sample {alert.value} {alert.unit} · configured demo limit {alert.limit} {alert.unit}</span>
                <Badge tone="amber">{alert.demoSeverity}</Badge>
              </article>
            )) : <p style={{ margin: '14px 0 0', color: '#64748b', fontSize: 13 }}>No active demo threshold condition.</p>}
            <p style={{ margin: '12px 0 0', color: '#64748b', fontSize: 11 }}>Demo alerts and recovery events exist only in this page session; nothing is persisted.</p>
          </section>

          <section aria-label="Demo alert history" style={{ ...CARD, padding: 18 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
              <h2 style={{ margin: 0, fontSize: 17 }}>Demo alert history</h2>
              <button type="button" onClick={() => dispatch({ type: 'clear-history' })} style={{ ...buttonStyle(false), padding: '7px 9px' }}>Clear local history</button>
            </div>
            {state.events.length ? (
              <div style={{ marginTop: 10, overflowX: 'auto' }}>
                <table style={{ width: '100%', minWidth: 390, borderCollapse: 'collapse', fontSize: 12 }}>
                  <thead><tr style={{ color: '#64748b', textAlign: 'left' }}><th style={{ padding: '8px 5px' }}>Time</th><th style={{ padding: '8px 5px' }}>Event</th><th style={{ padding: '8px 5px' }}>Sample / limit</th><th style={{ padding: '8px 5px' }}>Label</th></tr></thead>
                  <tbody>{state.events.map((event) => <tr key={event.id}>
                    <td style={{ padding: '8px 5px', borderTop: '1px solid #e2e8f0' }}>{event.timestamp}</td>
                    <td style={{ padding: '8px 5px', borderTop: '1px solid #e2e8f0' }}>{event.event}</td>
                    <td style={{ padding: '8px 5px', borderTop: '1px solid #e2e8f0' }}>{event.value} / {event.limit} {event.unit}</td>
                    <td style={{ padding: '8px 5px', borderTop: '1px solid #e2e8f0' }}>{event.label} · {event.demoSeverity}</td>
                  </tr>)}</tbody>
                </table>
              </div>
            ) : <p style={{ margin: '14px 0 0', color: '#64748b', fontSize: 13 }}>Choose a threshold scenario to create local demo history.</p>}
          </section>
        </div>

        <section aria-label="Synthetic sample history" style={{ ...CARD, padding: 18, marginTop: 16 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
            <h2 style={{ margin: 0, fontSize: 17 }}>Recent sample history</h2><Badge>SIMULATED · THIS SESSION</Badge>
          </div>
          <div style={{ marginTop: 10, overflowX: 'auto' }}>
            <table style={{ width: '100%', minWidth: 470, borderCollapse: 'collapse', fontSize: 12 }}>
              <thead><tr style={{ color: '#64748b', textAlign: 'left' }}><th style={{ padding: '8px 5px' }}>Time</th><th style={{ padding: '8px 5px' }}>Scenario</th><th style={{ padding: '8px 5px' }}>BPM sample</th><th style={{ padding: '8px 5px' }}>SpO2 sample</th><th style={{ padding: '8px 5px' }}>State</th></tr></thead>
              <tbody>{state.samples.map((sample) => <tr key={sample.id}>
                <td style={{ padding: '8px 5px', borderTop: '1px solid #e2e8f0' }}>{sample.timestamp}</td>
                <td style={{ padding: '8px 5px', borderTop: '1px solid #e2e8f0' }}>{sample.label}</td>
                <td style={{ padding: '8px 5px', borderTop: '1px solid #e2e8f0' }}>{sample.heartRate === null ? 'Unavailable' : `${sample.heartRate} bpm`}</td>
                <td style={{ padding: '8px 5px', borderTop: '1px solid #e2e8f0' }}>{sample.spo2 === null ? 'Unavailable' : `${sample.spo2}%`}</td>
                <td style={{ padding: '8px 5px', borderTop: '1px solid #e2e8f0' }}>{sample.state}</td>
              </tr>)}</tbody>
            </table>
          </div>
        </section>
      </div>
    </main>
  );
}
