import React from 'react';
import { Link } from 'react-router-dom';

const demoPatients = [
  { id: 'DEMO-001', name: 'Sample Patient 01', heartRate: 72, spo2: 97, status: 'Example stable', alert: 'No active demo alert' },
  { id: 'DEMO-002', name: 'Sample Patient 02', heartRate: 88, spo2: 95, status: 'Example review', alert: 'Sample reading review' },
  { id: 'DEMO-003', name: 'Sample Patient 03', heartRate: 104, spo2: 93, status: 'Example alert', alert: 'Simulated threshold scenario' },
  { id: 'DEMO-004', name: 'Sample Patient 04', heartRate: 66, spo2: 98, status: 'Example stable', alert: 'No active demo alert' },
];

const patientHistory = [
  { time: '10:30', heartRate: 72, spo2: 97 },
  { time: '10:15', heartRate: 75, spo2: 97 },
  { time: '10:00', heartRate: 71, spo2: 98 },
  { time: '09:45', heartRate: 74, spo2: 96 },
];

const heartRateTrend = [68, 70, 72, 71, 75, 73, 72];
const oxygenTrend = [96, 97, 96, 98, 97, 97, 97];

const pageStyle = {
  minHeight: '100vh',
  padding: '24px 20px 48px',
  background: 'var(--bg-base, #f8fafc)',
  color: 'var(--text-primary, #0f172a)',
  fontFamily: 'var(--font-sans, sans-serif)',
};

const cardStyle = {
  background: 'var(--bg-surface, #ffffff)',
  border: '1px solid var(--border-subtle, #e2e8f0)',
  borderRadius: 16,
  boxShadow: 'var(--shadow-card, 0 4px 12px rgba(15, 23, 42, 0.05))',
};

function DemoBadge({ children = 'DEMO MODE · SYNTHETIC DATA' }) {
  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        border: '1px solid #bfdbfe',
        borderRadius: 999,
        padding: '7px 11px',
        background: '#eff6ff',
        color: '#1d4ed8',
        fontSize: 10,
        fontWeight: 800,
        letterSpacing: '0.07em',
        lineHeight: 1.2,
      }}
    >
      {children}
    </span>
  );
}

function DemoHeader({ active }) {
  const navLinkStyle = (key) => ({
    color: active === key ? '#0f766e' : 'var(--text-secondary, #475569)',
    background: active === key ? '#f0fdfa' : 'transparent',
    border: `1px solid ${active === key ? '#99f6e4' : 'transparent'}`,
    borderRadius: 9,
    padding: '9px 12px',
    fontSize: 13,
    fontWeight: 700,
    textDecoration: 'none',
    whiteSpace: 'nowrap',
  });

  return (
    <header
      style={{
        maxWidth: 1240,
        margin: '0 auto 26px',
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 14,
      }}
    >
      <Link to="/" style={{ color: 'var(--text-primary, #0f172a)', fontWeight: 800, fontSize: 18, textDecoration: 'none' }}>
        CareLoop
      </Link>
      <nav aria-label="Demo navigation" style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 5 }}>
        <Link to="/demo" style={navLinkStyle('home')}>Demo home</Link>
        <Link to="/demo/patient" style={navLinkStyle('patient')}>Patient demo</Link>
        <Link to="/demo/staff" style={navLinkStyle('staff')}>Staff demo</Link>
        <Link to="/demo/sensor-lab" style={navLinkStyle('sensor-lab')}>Sensor scenario lab</Link>
        <Link to="/iot-monitoring" style={{ ...navLinkStyle('iot'), color: '#065f46', background: '#ecfdf5', borderColor: '#99f6e4' }}>
          Live raw IoT
        </Link>
      </nav>
    </header>
  );
}

function DemoPage({ active, children }) {
  return (
    <main style={pageStyle}>
      <DemoHeader active={active} />
      <div style={{ maxWidth: 1240, margin: '0 auto' }}>{children}</div>
    </main>
  );
}

function DemoNotice({ children }) {
  return (
    <div
      role="note"
      style={{
        margin: '18px 0 24px',
        padding: '13px 16px',
        border: '1px solid #fcd34d',
        borderLeft: '4px solid #d97706',
        borderRadius: 10,
        background: '#fffbeb',
        color: '#78350f',
        fontSize: 13,
        lineHeight: 1.55,
      }}
    >
      <strong>SIMULATED EXAMPLE ONLY.</strong> {children}
    </div>
  );
}

function SectionTitle({ eyebrow, title, detail }) {
  return (
    <div style={{ marginBottom: 18 }}>
      <div style={{ color: 'var(--accent-blue, #0284c7)', fontSize: 10, fontWeight: 800, letterSpacing: '0.09em', textTransform: 'uppercase', marginBottom: 7 }}>
        {eyebrow}
      </div>
      <h1 style={{ margin: 0, fontSize: 'clamp(27px, 4vw, 38px)', letterSpacing: '-0.035em', lineHeight: 1.15 }}>{title}</h1>
      {detail && <p style={{ margin: '9px 0 0', color: 'var(--text-secondary, #475569)', fontSize: 14, lineHeight: 1.6 }}>{detail}</p>}
    </div>
  );
}

function MetricCard({ label, value, unit, accent, footnote }) {
  return (
    <section style={{ ...cardStyle, padding: 20, borderTop: `3px solid ${accent}` }}>
      <div style={{ color: 'var(--text-muted, #64748b)', fontSize: 12, fontWeight: 700 }}>{label}</div>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 7, marginTop: 12 }}>
        <strong style={{ color: 'var(--text-primary, #0f172a)', fontSize: 38, letterSpacing: '-0.04em' }}>{value}</strong>
        <span style={{ color: 'var(--text-secondary, #475569)', fontSize: 14, fontWeight: 700 }}>{unit}</span>
      </div>
      <div style={{ marginTop: 12, display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 7 }}>
        <DemoBadge>SIMULATED</DemoBadge>
        <span style={{ color: 'var(--text-muted, #64748b)', fontSize: 11 }}>{footnote}</span>
      </div>
    </section>
  );
}

function TrendCard({ title, values, unit, color }) {
  const width = 420;
  const height = 120;
  const min = Math.min(...values) - 1;
  const max = Math.max(...values) + 1;
  const coordinates = values.map((value, index) => {
    const x = 16 + (index * (width - 32)) / (values.length - 1);
    const y = height - 18 - ((value - min) / (max - min)) * (height - 36);
    return { x, y, value };
  });
  const points = coordinates.map(({ x, y }) => `${x},${y}`).join(' ');

  return (
    <section style={{ ...cardStyle, padding: 18, minWidth: 0 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginBottom: 7 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>{title}</h3>
        <DemoBadge>SIMULATED</DemoBadge>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${title} synthetic sample trend`} style={{ display: 'block', width: '100%', height: 'auto' }}>
        {[25, 60, 95].map((y) => <line key={y} x1="14" x2="406" y1={y} y2={y} stroke="#e2e8f0" strokeDasharray="4 5" />)}
        <polyline points={points} fill="none" stroke={color} strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
        {coordinates.map(({ x, y, value }, index) => (
          <circle key={`${index}-${value}`} cx={x} cy={y} r="4" fill="#ffffff" stroke={color} strokeWidth="2.5" />
        ))}
      </svg>
      <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-muted, #64748b)', fontSize: 10, marginTop: 1 }}>
        <span>09:00</span><span>09:10</span><span>09:20</span><span>09:30</span><span>09:40</span><span>09:50</span><span>10:00</span>
      </div>
      <div style={{ marginTop: 10, color: 'var(--text-secondary, #475569)', fontSize: 11 }}>Example trend · {unit} · not a live measurement</div>
    </section>
  );
}

function ReturnLinks() {
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 22 }}>
      <Link to="/demo" style={buttonStyle('secondary')}>← Demo home</Link>
      <Link to="/" style={buttonStyle('secondary')}>Return to CareLoop home</Link>
    </div>
  );
}

function buttonStyle(tone = 'primary') {
  const primary = tone === 'primary';
  return {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 9,
    border: `1px solid ${primary ? '#0b1528' : '#cbd5e1'}`,
    padding: '11px 15px',
    background: primary ? '#0b1528' : '#ffffff',
    color: primary ? '#ffffff' : '#334155',
    fontSize: 13,
    fontWeight: 700,
    textDecoration: 'none',
  };
}

export function DemoModeHome() {
  return (
    <DemoPage active="home">
      <div style={{ ...cardStyle, padding: 'clamp(22px, 4vw, 38px)' }}>
        <DemoBadge />
        <div style={{ marginTop: 18 }}>
          <SectionTitle
            eyebrow="Presentation workspace"
            title="Explore CareLoop Demo Mode"
            detail="Choose a sample patient or staff view. These pages use fixed synthetic examples and do not sign in, contact the backend, or access patient records."
          />
        </div>
        <DemoNotice>
          Every name, reading, alert, and status on the demo dashboards is synthetic. Nothing here is a real patient record or a clinically interpreted sensor measurement.
        </DemoNotice>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 290px), 1fr))', gap: 16 }}>
          <section style={{ ...cardStyle, padding: 22, boxShadow: 'none' }}>
            <div style={{ color: '#0d9488', fontSize: 11, fontWeight: 800, letterSpacing: '0.08em', textTransform: 'uppercase' }}>Synthetic patient workspace</div>
            <h2 style={{ margin: '10px 0 8px', fontSize: 21 }}>Patient Demo Dashboard</h2>
            <p style={{ margin: '0 0 18px', color: 'var(--text-secondary, #475569)', fontSize: 13, lineHeight: 1.6 }}>
              View a clearly labelled sample profile, simulated vital cards, example trends, and demonstration alerts.
            </p>
            <Link to="/demo/patient" style={buttonStyle()}>Open Patient Demo →</Link>
          </section>
          <section style={{ ...cardStyle, padding: 22, boxShadow: 'none' }}>
            <div style={{ color: '#7c3aed', fontSize: 11, fontWeight: 800, letterSpacing: '0.08em', textTransform: 'uppercase' }}>Synthetic staff workspace</div>
            <h2 style={{ margin: '10px 0 8px', fontSize: 21 }}>Staff Demo Dashboard</h2>
            <p style={{ margin: '0 0 18px', color: 'var(--text-secondary, #475569)', fontSize: 13, lineHeight: 1.6 }}>
              Review a sample patient list, monitoring summary cards, and example alerts—all generated for this presentation.
            </p>
            <Link to="/demo/staff" style={buttonStyle()}>Open Staff Demo →</Link>
          </section>
          <section style={{ ...cardStyle, padding: 22, boxShadow: 'none' }}>
            <div style={{ color: '#b45309', fontSize: 11, fontWeight: 800, letterSpacing: '0.08em', textTransform: 'uppercase' }}>Interactive synthetic scenarios</div>
            <h2 style={{ margin: '10px 0 8px', fontSize: 21 }}>Sensor Scenario Lab</h2>
            <p style={{ margin: '0 0 18px', color: 'var(--text-secondary, #475569)', fontSize: 13, lineHeight: 1.6 }}>
              Demonstrate configurable sample thresholds, alert recovery, no-finger, disconnected, and invalid-reading states. All activity stays in this browser session.
            </p>
            <Link to="/demo/sensor-lab" style={buttonStyle()}>Open Sensor Scenario Lab →</Link>
          </section>
        </div>
        <section style={{ marginTop: 18, padding: 18, borderRadius: 12, background: '#ecfdf5', border: '1px solid #a7f3d0' }}>
          <div style={{ color: '#065f46', fontSize: 13, fontWeight: 800 }}>Real hardware stream is separate</div>
          <p style={{ margin: '6px 0 12px', color: '#166534', fontSize: 12, lineHeight: 1.55 }}>
            The IoT page shows raw ESP32 IR/RED and MPU6050 AX/AY/AZ values. Those raw signals are not BPM or SpO₂.
          </p>
          <Link to="/iot-monitoring" style={{ ...buttonStyle('secondary'), borderColor: '#6ee7b7', color: '#065f46' }}>Open Live IoT Monitoring →</Link>
        </section>
        <div style={{ marginTop: 20 }}><Link to="/" style={{ color: 'var(--text-muted, #64748b)', fontSize: 12, fontWeight: 700, textDecoration: 'none' }}>← Return to CareLoop home</Link></div>
      </div>
    </DemoPage>
  );
}

export function PatientDemoDashboard() {
  return (
    <DemoPage active="patient">
      <SectionTitle
        eyebrow="Patient workspace · synthetic example"
        title="Patient Demo Dashboard"
        detail="A fixed presentation profile with sample trends and alerts. No real person, device measurement, or clinical decision is represented."
      />
      <DemoNotice>
        Demo Patient 01 is a fictional profile. Heart rate and SpO₂ below are simulated sample values, not readings from the ESP32, and are not validated medical measurements.
      </DemoNotice>

      <section style={{ ...cardStyle, padding: 19, display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 16, marginBottom: 16 }}>
        <div>
          <DemoBadge>DEMO PATIENT · SYNTHETIC</DemoBadge>
          <h2 style={{ margin: '10px 0 4px', fontSize: 20 }}>Demo Patient 01</h2>
          <div style={{ color: 'var(--text-secondary, #475569)', fontSize: 12 }}>Sample profile ID: DEMO-001 · Example monitoring workspace</div>
        </div>
        <div style={{ padding: '10px 13px', borderRadius: 10, background: '#eff6ff', color: '#1d4ed8', fontSize: 12, fontWeight: 800 }}>
          DEMO DEVICE · SIMULATED FEED
        </div>
      </section>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 220px), 1fr))', gap: 14, marginBottom: 16 }}>
        <MetricCard label="Example heart rate" value="72" unit="bpm" accent="#0d9488" footnote="sample value" />
        <MetricCard label="Example SpO₂" value="97" unit="%" accent="#0284c7" footnote="sample value" />
        <section style={{ ...cardStyle, padding: 20, borderTop: '3px solid #7c3aed' }}>
          <div style={{ color: 'var(--text-muted, #64748b)', fontSize: 12, fontWeight: 700 }}>Monitoring source</div>
          <strong style={{ display: 'block', marginTop: 13, fontSize: 18 }}>Static demo data</strong>
          <div style={{ marginTop: 12 }}><DemoBadge>NO HARDWARE VITALS</DemoBadge></div>
        </section>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 320px), 1fr))', gap: 14 }}>
        <TrendCard title="Heart-rate example trend" values={heartRateTrend} unit="bpm" color="#0d9488" />
        <TrendCard title="SpO₂ example trend" values={oxygenTrend} unit="%" color="#0284c7" />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 320px), 1fr))', gap: 14, marginTop: 14 }}>
        <section style={{ ...cardStyle, padding: 18 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, marginBottom: 12 }}>
            <h2 style={{ margin: 0, fontSize: 16 }}>Recent sample readings</h2><DemoBadge>SIMULATED</DemoBadge>
          </div>
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 360, fontSize: 12 }}>
              <thead><tr style={{ color: 'var(--text-muted, #64748b)', textAlign: 'left' }}>
                <th style={tableHeadStyle}>Time</th><th style={tableHeadStyle}>Heart rate</th><th style={tableHeadStyle}>SpO₂</th><th style={tableHeadStyle}>Source</th>
              </tr></thead>
              <tbody>{patientHistory.map((row) => (
                <tr key={row.time}>
                  <td style={tableCellStyle}>{row.time}</td><td style={tableCellStyle}>{row.heartRate} bpm</td><td style={tableCellStyle}>{row.spo2}%</td><td style={tableCellStyle}><span style={{ color: '#1d4ed8', fontWeight: 800 }}>Sample</span></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </section>
        <section style={{ ...cardStyle, padding: 18 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, marginBottom: 12 }}>
            <h2 style={{ margin: 0, fontSize: 16 }}>Example alerts</h2><DemoBadge>NOT LIVE</DemoBadge>
          </div>
          <DemoAlert title="Example review scenario" detail="A sample reading is shown for demonstrating the alert panel layout." tone="blue" />
          <DemoAlert title="Example device status" detail="This card is static demo content and does not report the ESP32 connection state." tone="teal" />
        </section>
      </div>

      <section style={{ ...cardStyle, padding: 18, marginTop: 14, display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 14 }}>
        <div>
          <div style={{ fontSize: 14, fontWeight: 800 }}>Want the actual ESP32 stream?</div>
          <div style={{ marginTop: 5, color: 'var(--text-secondary, #475569)', fontSize: 12, lineHeight: 1.5 }}>
            The live page shows raw IR/RED and AX/AY/AZ values separately; it does not calculate BPM or SpO₂.
          </div>
        </div>
        <Link to="/iot-monitoring" style={{ ...buttonStyle('secondary'), borderColor: '#6ee7b7', color: '#065f46' }}>Open Live IoT Monitoring →</Link>
      </section>
      <ReturnLinks />
    </DemoPage>
  );
}

export function StaffDemoDashboard() {
  return (
    <DemoPage active="staff">
      <SectionTitle
        eyebrow="Staff workspace · synthetic example"
        title="Staff Demo Dashboard"
        detail="A read-only presentation view of fictional patient summaries and example alerts. No authentication is bypassed and no backend data is loaded."
      />
      <DemoNotice>All patient IDs, readings, statuses, and alerts on this page are generated examples. They are not clinical records or real-time monitoring results.</DemoNotice>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 190px), 1fr))', gap: 14, marginBottom: 16 }}>
        <SummaryCard label="Sample patients" value="4" note="synthetic records" color="#0284c7" />
        <SummaryCard label="Example alerts" value="2" note="demo scenarios" color="#d97706" />
        <SummaryCard label="Sample readings" value="28" note="static demo values" color="#0d9488" />
      </div>

      <section style={{ ...cardStyle, padding: 18 }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 10, marginBottom: 12 }}>
          <h2 style={{ margin: 0, fontSize: 17 }}>Patient monitoring summary</h2><DemoBadge>ALL DATA SYNTHETIC</DemoBadge>
        </div>
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 720, fontSize: 12 }}>
            <thead><tr style={{ color: 'var(--text-muted, #64748b)', textAlign: 'left', background: 'var(--bg-base, #f8fafc)' }}>
              <th style={tableHeadStyle}>Demo ID</th><th style={tableHeadStyle}>Sample profile</th><th style={tableHeadStyle}>Heart rate</th><th style={tableHeadStyle}>SpO₂</th><th style={tableHeadStyle}>Example status</th><th style={tableHeadStyle}>Data label</th>
            </tr></thead>
            <tbody>{demoPatients.map((patient) => (
              <tr key={patient.id}>
                <td style={tableCellStyle}><strong>{patient.id}</strong></td>
                <td style={tableCellStyle}>{patient.name}</td>
                <td style={tableCellStyle}>{patient.heartRate} bpm</td>
                <td style={tableCellStyle}>{patient.spo2}%</td>
                <td style={tableCellStyle}>{patient.status}</td>
                <td style={tableCellStyle}><DemoBadge>SIMULATED</DemoBadge></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <p style={{ color: 'var(--text-muted, #64748b)', fontSize: 11, lineHeight: 1.5, margin: '12px 0 0' }}>
          Values are fixed demonstration examples. They are not pulled from the live hardware receiver or a database.
        </p>
      </section>

      <section style={{ ...cardStyle, padding: 18, marginTop: 14 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, marginBottom: 12 }}>
          <h2 style={{ margin: 0, fontSize: 17 }}>Example alert queue</h2><DemoBadge>SIMULATED ONLY</DemoBadge>
        </div>
        <DemoAlert title="DEMO-002 · Sample reading review" detail="Example alert row to demonstrate staff triage presentation. No action is available." tone="blue" />
        <DemoAlert title="DEMO-003 · Simulated threshold scenario" detail="Static sample content. This is not a live alert and does not reflect a patient's condition." tone="amber" />
      </section>

      <section style={{ ...cardStyle, padding: 18, marginTop: 14, display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 14 }}>
        <div>
          <div style={{ fontSize: 14, fontWeight: 800 }}>Live hardware stream</div>
          <div style={{ marginTop: 5, color: 'var(--text-secondary, #475569)', fontSize: 12 }}>Open the separate raw ESP32 feed; these values are not interpreted as clinical vitals.</div>
        </div>
        <Link to="/iot-monitoring" style={{ ...buttonStyle('secondary'), borderColor: '#6ee7b7', color: '#065f46' }}>Open Live IoT Monitoring →</Link>
      </section>
      <ReturnLinks />
    </DemoPage>
  );
}

function SummaryCard({ label, value, note, color }) {
  return (
    <section style={{ ...cardStyle, padding: 18, borderTop: `3px solid ${color}` }}>
      <div style={{ color: 'var(--text-muted, #64748b)', fontSize: 12, fontWeight: 700 }}>{label}</div>
      <div style={{ marginTop: 8, fontSize: 32, fontWeight: 800, letterSpacing: '-0.04em' }}>{value}</div>
      <div style={{ marginTop: 4, color: 'var(--text-secondary, #475569)', fontSize: 11 }}>{note}</div>
    </section>
  );
}

function DemoAlert({ title, detail, tone }) {
  const color = tone === 'amber' ? '#b45309' : tone === 'teal' ? '#0f766e' : '#1d4ed8';
  const background = tone === 'amber' ? '#fffbeb' : tone === 'teal' ? '#f0fdfa' : '#eff6ff';
  return (
    <div style={{ display: 'flex', gap: 11, padding: '12px 13px', borderRadius: 10, border: `1px solid ${tone === 'amber' ? '#fde68a' : tone === 'teal' ? '#99f6e4' : '#bfdbfe'}`, background, marginTop: 9 }}>
      <span aria-hidden="true" style={{ width: 8, height: 8, flex: '0 0 8px', borderRadius: '50%', background: color, marginTop: 5 }} />
      <div><div style={{ color, fontSize: 12, fontWeight: 800 }}>{title}</div><div style={{ marginTop: 4, color: 'var(--text-secondary, #475569)', fontSize: 11, lineHeight: 1.5 }}>{detail}</div></div>
    </div>
  );
}

const tableHeadStyle = { padding: '10px 9px', borderBottom: '1px solid var(--border-subtle, #e2e8f0)', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.04em', whiteSpace: 'nowrap' };
const tableCellStyle = { padding: '11px 9px', borderBottom: '1px solid var(--border-subtle, #e2e8f0)', color: 'var(--text-secondary, #475569)', whiteSpace: 'nowrap' };
