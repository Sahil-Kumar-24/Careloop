import React from 'react';
import { Link } from 'react-router-dom';

const RECEIVER_DASHBOARD_URL = (process.env.REACT_APP_IOT_RECEIVER_URL || '').trim();

export default function LiveIotMonitoring() {
  return (
    <main
      style={{
        minHeight: '100vh',
        background: 'var(--bg-base, #f8fafc)',
        color: 'var(--text-primary, #0f172a)',
        fontFamily: 'var(--font-sans, sans-serif)',
        padding: '28px 20px 40px',
      }}
    >
      <div style={{ maxWidth: 1240, margin: '0 auto' }}>
        <header
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 16,
            marginBottom: 24,
          }}
        >
          <Link
            to="/"
            style={{
              color: 'var(--text-secondary, #475569)',
              fontSize: 14,
              fontWeight: 700,
              textDecoration: 'none',
            }}
          >
            ← Back to CareLoop
          </Link>
          <span
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
              border: '1px solid #bfdbfe',
              borderRadius: 999,
              padding: '7px 12px',
              background: '#eff6ff',
              color: '#1e40af',
              fontSize: 11,
              fontWeight: 800,
              letterSpacing: '0.06em',
              textTransform: 'uppercase',
            }}
          >
            <span aria-hidden="true" style={{ width: 8, height: 8, borderRadius: '50%', background: '#64748b' }} />
            {RECEIVER_DASHBOARD_URL ? 'Local receiver configured' : 'Stored telemetry available'}
          </span>
        </header>

        <section
          style={{
            background: 'var(--bg-surface, #ffffff)',
            border: '1px solid var(--border-subtle, #e2e8f0)',
            borderRadius: 18,
            boxShadow: 'var(--shadow-card, 0 4px 12px rgba(15, 23, 42, 0.06))',
            overflow: 'hidden',
          }}
        >
          <div style={{ padding: 'clamp(22px, 4vw, 40px)' }}>
            <div
              style={{
                color: 'var(--accent-blue, #0284c7)',
                fontSize: 11,
                fontWeight: 800,
                letterSpacing: '0.08em',
                textTransform: 'uppercase',
                marginBottom: 10,
              }}
            >
              CareLoop · Live IoT Monitoring
            </div>
            <h1 style={{ margin: '0 0 12px', fontSize: 'clamp(28px, 4vw, 40px)', lineHeight: 1.15, letterSpacing: '-0.03em' }}>
              Live raw readings from ESP32 hardware
            </h1>
            <p style={{ margin: 0, maxWidth: 820, color: 'var(--text-secondary, #475569)', fontSize: 15, lineHeight: 1.65 }}>
              This embedded view is the separate local receiver dashboard for MAX30102 and MPU6050 output when that receiver is running.
            </p>

            <div
              role="note"
              style={{
                marginTop: 22,
                padding: '15px 17px',
                border: '1px solid #fcd34d',
                borderLeft: '4px solid #d97706',
                borderRadius: 10,
                background: '#fffbeb',
                color: '#78350f',
              }}
            >
              <strong style={{ display: 'block', marginBottom: 5, fontSize: 13 }}>
                Raw sensor values — not clinical measurements
              </strong>
              <span style={{ fontSize: 13, lineHeight: 1.55 }}>
                IR and RED are raw optical sensor readings; AX, AY, and AZ are raw accelerometer readings. They are not BPM,
                SpO₂, validated vital signs, or a medical assessment.
              </span>
            </div>

            <section
              aria-label="CareLoop backend telemetry"
              style={{
                display: 'flex',
                flexWrap: 'wrap',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 16,
                marginTop: 16,
                padding: '16px 18px',
                border: '1px solid #99f6e4',
                borderRadius: 12,
                background: '#f0fdfa',
              }}
            >
              <div style={{ maxWidth: 760 }}>
                <strong style={{ display: 'block', color: '#115e59', fontSize: 14, marginBottom: 5 }}>
                  CareLoop stored telemetry · sign-in required
                </strong>
                <span style={{ color: '#334155', fontSize: 13, lineHeight: 1.55 }}>
                  To review raw samples stored by the CareLoop backend, sign in with the synthetic patient account and open
                  “Raw device telemetry” in the patient workspace.
                </span>
              </div>
              <Link
                to="/login?email=demo.patient%40careloop.invalid"
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  minHeight: 40,
                  padding: '9px 13px',
                  borderRadius: 9,
                  background: '#0f766e',
                  color: '#ffffff',
                  fontSize: 13,
                  fontWeight: 700,
                  textDecoration: 'none',
                  whiteSpace: 'nowrap',
                }}
              >
                Sign in as synthetic patient
              </Link>
            </section>
          </div>

          {RECEIVER_DASHBOARD_URL ? (
            <div style={{ padding: '0 clamp(16px, 3vw, 32px) 24px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, padding: '12px 15px', border: '1px solid var(--border-subtle, #e2e8f0)', borderBottom: 0, borderRadius: '12px 12px 0 0', background: 'var(--bg-base, #f8fafc)' }}>
                <span style={{ color: 'var(--text-secondary, #475569)', fontSize: 13, fontWeight: 700 }}>Configured local ESP32 receiver</span>
                <a href={RECEIVER_DASHBOARD_URL} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--accent-blue, #0284c7)', fontSize: 13, fontWeight: 700, textDecoration: 'none' }}>
                  Open receiver in a new tab ↗
                </a>
              </div>
              <iframe
                title="Live raw ESP32 sensor readings from the configured receiver dashboard"
                src={RECEIVER_DASHBOARD_URL}
                loading="eager"
                style={{ display: 'block', width: '100%', height: 'min(72vh, 820px)', minHeight: 480, border: '1px solid var(--border-subtle, #e2e8f0)', borderRadius: '0 0 12px 12px', background: '#ffffff' }}
              />
            </div>
          ) : (
            <div role="status" style={{ margin: '0 clamp(16px, 3vw, 32px) 24px', padding: 18, border: '1px solid #cbd5e1', borderRadius: 12, background: '#f8fafc', color: '#475569' }}>
              <strong style={{ display: 'block', color: '#0f172a', marginBottom: 6 }}>Local receiver feed is not configured</strong>
              <span style={{ fontSize: 13, lineHeight: 1.55 }}>
                This page will not embed an unrelated local service. Sign in above and open “Raw device telemetry” to view the readings stored for the synthetic demo patient.
              </span>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
