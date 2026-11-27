import React from 'react';

const formatTime = (value) => {
  if (!value) return 'Not available';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
};

const freshnessLabel = (value, lang) => {
  const labels = lang === 'hi'
    ? { fresh: 'हाल का', stale: 'पुराना', no_data: 'डेटा नहीं', simulated_only: 'केवल सिम्युलेटेड', unknown: 'अज्ञात' }
    : { fresh: 'Recent', stale: 'Stale', no_data: 'No recent data', simulated_only: 'Simulated only', unavailable: 'Unavailable', unknown: 'Unknown' };
  return labels[value] || labels.unknown;
};

export default function CareGuideContextCard({ context, loading, error, onRefresh, lang = 'en' }) {
  const summary = context?.context;
  const experimental = summary?.experimental_estimates;
  const rawSample = summary?.latest_raw_sample;
  const measurements = summary?.recorded_measurements || [];
  const symptomsUnavailable = summary?.sources?.patient_symptoms === 'unavailable';
  const isHindi = lang === 'hi';

  return (
    <section
      aria-label="Care Guide health data context"
      style={{
        margin: '0 0 14px',
        padding: '14px 16px',
        border: '1px solid var(--border-subtle, #dbe4ee)',
        borderRadius: 12,
        background: 'linear-gradient(120deg, rgba(13,148,136,0.06), rgba(59,130,246,0.035))',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
        <div>
          <strong style={{ color: 'var(--text-primary, #0f172a)', fontSize: 13 }}>
            {isHindi ? 'आपके हाल के स्वास्थ्य संदर्भ' : 'Your recent health context'}
          </strong>
          <div style={{ color: 'var(--text-muted, #64748b)', fontSize: 11, marginTop: 3 }}>
            {isHindi ? 'पिछले 7 दिनों की केवल आपके खाते से जुड़ी जानकारी' : 'Only records linked to your signed-in account · last 7 days'}
          </div>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          style={{ border: '1px solid #cbd5e1', borderRadius: 8, padding: '6px 10px', background: '#fff', color: '#334155', fontSize: 11, fontWeight: 700, cursor: loading ? 'wait' : 'pointer' }}
        >
          {loading ? (isHindi ? 'जाँच रहे हैं…' : 'Checking…') : (isHindi ? 'रीफ़्रेश' : 'Refresh context')}
        </button>
      </div>

      {error ? (
        <div role="status" style={{ marginTop: 10, color: '#9a3412', fontSize: 12 }}>
          {isHindi ? 'हाल का संदर्भ अभी उपलब्ध नहीं है। सामान्य प्रश्न फिर भी पूछे जा सकते हैं।' : 'Recent context is unavailable right now. You can still ask general questions.'}
        </div>
      ) : loading && !summary ? (
        <div role="status" style={{ marginTop: 10, color: '#475569', fontSize: 12 }}>
          {isHindi ? 'लक्षण और सेंसर संदर्भ लोड हो रहा है…' : 'Loading recent symptom and sensor context…'}
        </div>
      ) : summary ? (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 8, marginTop: 12 }}>
            <div style={{ background: 'rgba(255,255,255,0.8)', borderRadius: 9, padding: '9px 11px' }}>
              <div style={{ fontSize: 10, color: '#64748b', textTransform: 'uppercase', fontWeight: 800 }}>
                {isHindi ? 'सेंसर डेटा' : 'Sensor data'}
              </div>
              <div style={{ fontSize: 12, color: '#0f172a', fontWeight: 700, marginTop: 3 }}>
                {freshnessLabel(summary.sensor_freshness, lang)}
              </div>
              <div style={{ fontSize: 10, color: '#64748b', marginTop: 2 }}>
                {formatTime(summary.latest_sensor_at)}
              </div>
            </div>
            <div style={{ background: 'rgba(255,255,255,0.8)', borderRadius: 9, padding: '9px 11px' }}>
              <div style={{ fontSize: 10, color: '#64748b', textTransform: 'uppercase', fontWeight: 800 }}>
                {isHindi ? 'डिवाइस' : 'Device'}
              </div>
              <div style={{ fontSize: 12, color: '#0f172a', fontWeight: 700, marginTop: 3 }}>
                {summary.device_status === 'seen_recently' ? (isHindi ? 'हाल में देखा गया' : 'Seen recently') : summary.device_status === 'not_seen_recently' ? (isHindi ? 'हाल में नहीं देखा गया' : 'Not seen recently') : (isHindi ? 'स्थिति अज्ञात' : 'Status unknown')}
              </div>
              <div style={{ fontSize: 10, color: '#64748b', marginTop: 2 }}>{formatTime(summary.device_last_seen_at)}</div>
            </div>
            <div style={{ background: 'rgba(255,255,255,0.8)', borderRadius: 9, padding: '9px 11px' }}>
              <div style={{ fontSize: 10, color: '#64748b', textTransform: 'uppercase', fontWeight: 800 }}>
                {isHindi ? 'लक्षण चेक-इन' : 'Symptom check-ins'}
              </div>
              <div style={{ fontSize: 12, color: '#0f172a', fontWeight: 700, marginTop: 3 }}>
                {symptomsUnavailable ? (isHindi ? 'उपलब्ध नहीं' : 'Unavailable') : `${summary.symptom_report_count || 0} ${isHindi ? 'पिछले 7 दिनों में' : 'in the last 7 days'}`}
              </div>
              <div style={{ fontSize: 10, color: '#64748b', marginTop: 2 }}>{formatTime(summary.latest_symptom_at)}</div>
            </div>
          </div>

          {(measurements.length > 0 || experimental || rawSample) && (
            <div style={{ display: 'flex', gap: 7, flexWrap: 'wrap', marginTop: 10 }}>
              {measurements.map((reading) => (
                <span key={`${reading.measurement_type}-${reading.measured_at}`} style={{ borderRadius: 999, background: '#fff', border: '1px solid #dbe4ee', padding: '5px 9px', color: '#334155', fontSize: 10 }}>
                  {reading.measurement_type}: {reading.value ?? '—'} {reading.unit} · {reading.quality}
                </span>
              ))}
              {experimental?.pulse_bpm != null && (
                <span style={{ borderRadius: 999, background: '#fff7ed', border: '1px solid #fed7aa', padding: '5px 9px', color: '#9a3412', fontSize: 10 }}>
                  Experimental pulse {experimental.pulse_bpm} BPM
                </span>
              )}
              {experimental?.spo2_percent != null && (
                <span style={{ borderRadius: 999, background: '#fff7ed', border: '1px solid #fed7aa', padding: '5px 9px', color: '#9a3412', fontSize: 10 }}>
                  Experimental SpO₂ {experimental.spo2_percent}%
                </span>
              )}
              {experimental && (
                <span style={{ borderRadius: 999, background: '#f8fafc', border: '1px solid #dbe4ee', padding: '5px 9px', color: '#475569', fontSize: 10 }}>
                  PPG quality: {experimental.quality}
                </span>
              )}
              {rawSample && (
                <span style={{ flexBasis: '100%', color: '#475569', fontSize: 10, paddingTop: 2 }}>
                  Raw hardware counts only · IR {rawSample.ir_count ?? '—'} · RED {rawSample.red_count ?? '—'} · AX {rawSample.accel_x_raw ?? '—'} · AY {rawSample.accel_y_raw ?? '—'} · AZ {rawSample.accel_z_raw ?? '—'}
                </span>
              )}
            </div>
          )}
          {summary.simulated_measurement_count > 0 && (
            <div style={{ marginTop: 8, color: '#92400e', fontSize: 10 }}>
              {isHindi ? 'कुछ रिकॉर्ड सिम्युलेटेड के रूप में चिह्नित हैं; उन्हें वास्तविक माप नहीं माना गया है।' : `${summary.simulated_measurement_count} stored measurement(s) are marked simulated and are not treated as real measurements.`}
            </div>
          )}
        </>
      ) : null}

      <div style={{ marginTop: 10, paddingTop: 9, borderTop: '1px solid rgba(148,163,184,0.25)', color: '#64748b', fontSize: 10, lineHeight: 1.45 }}>
        {isHindi
          ? 'पल्स/SpO₂ अनुमान प्रयोगात्मक हैं और चिकित्सकीय रूप से मान्य नहीं हैं। Care Guide निदान नहीं करता; सामान्य रीडिंग भी आपात स्थिति को नकार नहीं सकती।'
          : 'Pulse/SpO₂ estimates are experimental and not clinically validated. Care Guide does not diagnose, and a reassuring reading cannot rule out an emergency.'}
      </div>
    </section>
  );
}
