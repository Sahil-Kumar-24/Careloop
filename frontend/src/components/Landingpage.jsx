import React from 'react';
import { useNavigate } from 'react-router-dom';
import {
  IconLogo,
  IconShieldCheck,
  IconArrowRight,
  IconCheck,
  IconStethoscope,
  IconNurse,
  IconPatient,
  IconCaregiver,
  IconAlertTriangle,
} from './Icons';

export default function LandingPage() {
  const navigate = useNavigate();

  return (
    <div
      style={{
        minHeight: '100vh',
        background: '#ffffff',
        color: '#0f172a',
        fontFamily: "'Plus Jakarta Sans', sans-serif",
      }}
    >
      {/* ======================================================== */}
      {/* 1. TOP NAVIGATION BAR                                    */}
      {/* ======================================================== */}
      <header
        style={{
          height: '70px',
          borderBottom: '1px solid #e2e8f0',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0 48px',
          background: '#ffffff',
          position: 'sticky',
          top: 0,
          zIndex: 50,
        }}
      >
        {/* Brand */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <IconLogo size={38} />
          <div>
            <div
              style={{
                fontSize: '18px',
                fontWeight: 800,
                color: '#0f172a',
                letterSpacing: '-0.02em',
              }}
            >
              CareLoop
            </div>
            <div style={{ fontSize: '10px', color: '#94a3b8', fontWeight: 600 }}>
              Follow-up after discharge
            </div>
          </div>
        </div>

        {/* Center Links */}
        <nav style={{ display: 'flex', alignItems: 'center', gap: '28px' }}>
          {[
            { label: 'Care Agents', id: 'care-agents' },
            { label: 'Platform Principle', id: 'platform' },
            { label: 'Four Roles', id: 'roles' },
            { label: 'How a Day Works', id: 'day-in-the-life' },
            { label: 'Safety & Privacy', id: 'transparency' },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                const el = document.getElementById(item.id);
                if (el) {
                  el.scrollIntoView({ behavior: 'smooth' });
                }
              }}
              style={{
                background: 'none',
                border: 'none',
                padding: '4px 8px',
                fontSize: '13px',
                fontWeight: 600,
                color: '#475569',
                cursor: 'pointer',
                transition: 'color 0.15s ease',
              }}
              onMouseEnter={(e) => (e.currentTarget.style.color = '#0284c7')}
              onMouseLeave={(e) => (e.currentTarget.style.color = '#475569')}
            >
              {item.label}
            </button>
          ))}
        </nav>

        {/* Right CTA */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
          <button
            type="button"
            onClick={() => navigate('/login')}
            style={{
              background: 'none',
              border: 'none',
              fontSize: '13px',
              fontWeight: 600,
              color: '#0f172a',
              cursor: 'pointer',
            }}
          >
            Sign in
          </button>

          <button
            type="button"
            onClick={() => navigate('/login?email=demo.doctor%40careloop.invalid')}
            style={{
              padding: '9px 18px',
              borderRadius: '24px',
              background: '#0b1528',
              color: '#ffffff',
              border: 'none',
              fontSize: '13px',
              fontWeight: 700,
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              transition: 'background 0.15s ease',
            }}
          >
            <span>Sign in</span>
            <IconArrowRight width={14} height={14} />
          </button>
        </div>
      </header>

      {/* ======================================================== */}
      {/* 2. HERO SECTION                                          */}
      {/* ======================================================== */}
      <section
        className="bg-grid-bhoomi"
        style={{
          padding: '60px 48px 70px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          maxWidth: '1360px',
          margin: '0 auto',
          position: 'relative',
        }}
      >
        {/* Left Hero Column */}
        <div style={{ maxWidth: '600px' }}>
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '8px',
              padding: '5px 12px',
              borderRadius: '16px',
              border: '1px solid #cbd5e1',
              background: '#ffffff',
              fontSize: '11px',
              fontWeight: 700,
              color: '#0284c7',
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
              marginBottom: '20px',
            }}
          >
            <IconShieldCheck width={14} height={14} />
            <span>POST-DISCHARGE RECOVERY SYSTEM</span>
            <span>CARELOOP CARE AGENTS PLATFORM</span>
          </div>

          <h1
            style={{
              fontSize: '44px',
              fontWeight: 800,
              lineHeight: 1.15,
              letterSpacing: '-0.035em',
              color: '#0b1528',
              marginBottom: '16px',
            }}
          >
            After discharge, nothing should go quiet.
            Agents do the routine. People make the calls.
          </h1>

          <p
            style={{
              fontSize: '16px',
              lineHeight: 1.6,
              color: '#475569',
              marginBottom: '26px',
            }}
          >
            CareLoop keeps the days after discharge from going quiet: it automates the routine, shows its reason for every alert, answers only from the patient's own papers, and makes sure a person closes every loop.
          </p>

          {/* Supporting Micro-Badges */}
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', marginBottom: '26px' }}>
            <span style={{ fontSize: '11px', fontWeight: 700, padding: '4px 10px', borderRadius: '12px', background: '#f1f5f9', color: '#334155', border: '1px solid #e2e8f0' }}>
              ✓ Every case arrives prepared
            </span>
            <span style={{ fontSize: '11px', fontWeight: 700, padding: '4px 10px', borderRadius: '12px', background: '#f1f5f9', color: '#334155', border: '1px solid #e2e8f0' }}>
              ✓ Autonomy is earned: shadow mode first
            </span>
            <span style={{ fontSize: '11px', fontWeight: 700, padding: '4px 10px', borderRadius: '12px', background: '#f1f5f9', color: '#334155', border: '1px solid #e2e8f0' }}>
              ✓ Pause all agents with one switch
            </span>
          </div>

          {/* Action Buttons */}
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '14px', marginBottom: '28px' }}>
            <button
              type="button"
              onClick={() => {
                const el = document.getElementById('roles');
                if (el) el.scrollIntoView({ behavior: 'smooth' });
              }}
              style={{
                padding: '12px 24px',
                borderRadius: '8px',
                background: '#0b1528',
                color: '#ffffff',
                border: 'none',
                fontSize: '14px',
                fontWeight: 700,
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
              }}
            >
              <span>Explore the four roles</span>
              <IconArrowRight width={15} height={15} />
            </button>

            <button
              type="button"
              onClick={() => navigate('/login')}
              style={{
                padding: '12px 22px',
                borderRadius: '8px',
                background: '#ffffff',
                color: '#0b1528',
                border: '1px solid #cbd5e1',
                fontSize: '14px',
                fontWeight: 700,
                cursor: 'pointer',
              }}
            >
              Sign in with password
            </button>

            <button
              type="button"
              onClick={() => navigate('/demo')}
              style={{
                padding: '12px 22px',
                borderRadius: '8px',
                background: '#eff6ff',
                color: '#1d4ed8',
                border: '1px solid #bfdbfe',
                fontSize: '14px',
                fontWeight: 700,
                cursor: 'pointer',
              }}
            >
              Explore Demo Mode
            </button>

            <button
              type="button"
              onClick={() => navigate('/iot-monitoring')}
              style={{
                padding: '12px 22px',
                borderRadius: '8px',
                background: '#ecfdf5',
                color: '#065f46',
                border: '1px solid #99f6e4',
                fontSize: '14px',
                fontWeight: 700,
                cursor: 'pointer',
              }}
            >
              Live IoT Monitoring
            </button>
          </div>

          {/* 3 Checkpoints */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '20px' }}>
            {[
              'Automates the routine · Proposes the rest · Humans decide',
              'Rules create flags; LLM drafts only',
              'Active post-discharge cohort',
            ].map((item, i) => (
              <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <span
                  style={{
                    width: '16px',
                    height: '16px',
                    borderRadius: '50%',
                    border: '1px solid #0d9488',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#0d9488',
                  }}
                >
                  <IconCheck width={10} height={10} />
                </span>
                <span style={{ fontSize: '12px', color: '#64748b', fontWeight: 600 }}>{item}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Right Floating Cohort Mockup */}
        <div style={{ position: 'relative', width: '540px' }}>
          {/* Top Floating Pill */}
          <div
            style={{
              position: 'absolute',
              top: '-16px',
              right: '24px',
              background: '#ffffff',
              borderRadius: '10px',
              padding: '8px 14px',
              boxShadow: '0 10px 25px rgba(0,0,0,0.08)',
              border: '1px solid #e2e8f0',
              display: 'flex',
              alignItems: 'center',
              gap: '10px',
              zIndex: 10,
            }}
          >
            <div
              style={{
                width: '28px',
                height: '28px',
                borderRadius: '6px',
                background: '#fef3c7',
                color: '#d97706',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <IconAlertTriangle width={15} height={15} />
            </div>
            <div>
              <div style={{ fontSize: '9px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase' }}>
                Open flags
              </div>
              <div style={{ fontSize: '11px', fontWeight: 800, color: '#0f172a' }}>
                3 active alerts
              </div>
            </div>
          </div>

          {/* Main Card Mockup */}
          <div
            style={{
              background: '#ffffff',
              borderRadius: '16px',
              border: '1px solid #e2e8f0',
              boxShadow: '0 20px 40px -10px rgba(15, 23, 42, 0.1)',
              padding: '24px',
            }}
          >
            <div style={{ fontSize: '10px', fontWeight: 800, color: '#0284c7', textTransform: 'uppercase', marginBottom: '4px' }}>
              PATIENT COHORT SUMMARY
            </div>
            <div style={{ fontSize: '17px', fontWeight: 800, color: '#0f172a', marginBottom: '16px' }}>
              Current Recovery Worklist
            </div>

            {/* Sub-cards */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '10px', marginBottom: '16px' }}>
              <div style={{ padding: '10px 12px', background: '#f8fafc', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
                <div style={{ fontSize: '9px', color: '#94a3b8', fontWeight: 700 }}>PATIENTS</div>
                <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', margin: '2px 0' }}>5</div>
                <div style={{ fontSize: '9px', color: '#059669', fontWeight: 600 }}>Active cohort</div>
              </div>

              <div style={{ padding: '10px 12px', background: '#f8fafc', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
                <div style={{ fontSize: '9px', color: '#94a3b8', fontWeight: 700 }}>CARE STAFF</div>
                <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', margin: '2px 0' }}>2</div>
                <div style={{ fontSize: '9px', color: '#0284c7', fontWeight: 600 }}>1 Doctor, 1 Nurse</div>
              </div>

              <div style={{ padding: '10px 12px', background: '#f8fafc', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
                <div style={{ fontSize: '9px', color: '#94a3b8', fontWeight: 700 }}>OPEN TASKS</div>
                <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', margin: '2px 0' }}>5</div>
                <div style={{ fontSize: '9px', color: '#d97706', fontWeight: 600 }}>Follow-ups due</div>
              </div>
            </div>

            {/* Signal Stream Visualization */}
            <div
              style={{
                height: '136px',
                background: '#f8fafc',
                borderRadius: '8px',
                border: '1px dashed #cbd5e1',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexDirection: 'column',
                padding: '12px 16px 8px',
                gap: '8px',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'flex-end',
                  justifyContent: 'center',
                  height: '80px',
                  gap: '10px',
                  width: '100%',
                  borderBottom: '2px solid #e2e8f0',
                  paddingBottom: '2px',
                }}
              >
                {[
                  { h: 42, label: '08:00' },
                  { h: 54, label: '10:00' },
                  { h: 68, label: '12:00' },
                  { h: 48, label: '14:00' },
                  { h: 72, label: '16:00' },
                  { h: 80, label: '18:00' },
                  { h: 64, label: '20:00' },
                  { h: 74, label: '22:00' },
                ].map((item, idx) => (
                  <div
                    key={idx}
                    style={{
                      display: 'flex',
                      flexDirection: 'column',
                      alignItems: 'center',
                      gap: '4px',
                    }}
                  >
                    <div
                      style={{
                        width: '18px',
                        height: `${item.h}px`,
                        borderRadius: '4px 4px 0 0',
                        background: 'linear-gradient(to top, #0284c7, #38bdf8)',
                      }}
                    />
                  </div>
                ))}
              </div>
              <div style={{ fontSize: '10px', color: '#64748b', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '6px' }}>
                <span style={{ width: '6px', height: '6px', borderRadius: '50%', background: '#10b981', display: 'inline-block' }} />
                <span>Simulated watch sensor readings (rules decide; LLM does not provide medical evaluation)</span>
              </div>
            </div>
          </div>

          {/* Bottom Floating Pill */}
          <div
            style={{
              position: 'absolute',
              bottom: '-16px',
              left: '20px',
              background: '#ffffff',
              borderRadius: '10px',
              padding: '8px 14px',
              boxShadow: '0 10px 25px rgba(0,0,0,0.08)',
              border: '1px solid #e2e8f0',
              display: 'flex',
              alignItems: 'center',
              gap: '10px',
              zIndex: 10,
            }}
          >
            <div
              style={{
                width: '28px',
                height: '28px',
                borderRadius: '6px',
                background: '#f0fdf4',
                color: '#15803d',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <IconCheck width={15} height={15} />
            </div>
            <div>
              <div style={{ fontSize: '9px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase' }}>
                Quality guard
              </div>
              <div style={{ fontSize: '11px', fontWeight: 800, color: '#0f172a' }}>
                Invalid 450 bpm filtered out from headline
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ======================================================== */}
      {/* 3. AT A GLANCE BANNER (Real Database Counts)             */}
      {/* ======================================================== */}
      <section
        style={{
          background: '#070e1c',
          color: '#ffffff',
          padding: '36px 48px',
          borderTop: '1px solid rgba(255, 255, 255, 0.08)',
        }}
      >
        <div
          style={{
            maxWidth: '1360px',
            margin: '0 auto',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '24px',
          }}
        >
          <div style={{ maxWidth: '380px' }}>
            <div style={{ fontSize: '10px', fontWeight: 800, color: '#38bdf8', letterSpacing: '0.06em', textTransform: 'uppercase' }}>
              DATABASE AT A GLANCE
            </div>
            <div style={{ fontSize: '17px', fontWeight: 800, lineHeight: 1.3, marginTop: '4px' }}>
              Operational registry counts for active post-discharge cohort.
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '48px', flexWrap: 'wrap' }}>
            <div>
              <div style={{ fontSize: '26px', fontWeight: 800, letterSpacing: '-0.02em', color: '#38bdf8' }}>5</div>
              <div style={{ fontSize: '11px', color: '#94a3b8' }}>Patients in cohort</div>
            </div>

            <div>
              <div style={{ fontSize: '26px', fontWeight: 800, letterSpacing: '-0.02em', color: '#34d399' }}>2</div>
              <div style={{ fontSize: '11px', color: '#94a3b8' }}>Care staff (1 MD, 1 RN)</div>
            </div>

            <div>
              <div style={{ fontSize: '26px', fontWeight: 800, letterSpacing: '-0.02em', color: '#fbbf24' }}>3</div>
              <div style={{ fontSize: '11px', color: '#94a3b8' }}>Open baseline flags</div>
            </div>

            <div>
              <div style={{ fontSize: '26px', fontWeight: 800, letterSpacing: '-0.02em', color: '#c084fc' }}>100%</div>
              <div style={{ fontSize: '11px', color: '#94a3b8' }}>Doctor-approved limits</div>
            </div>

            <div>
              <div style={{ fontSize: '26px', fontWeight: 800, letterSpacing: '-0.02em', color: '#f87171' }}>4-Step</div>
              <div style={{ fontSize: '11px', color: '#94a3b8' }}>Escalation ladder</div>
            </div>
          </div>
        </div>
        <div style={{ textAlign: 'center', fontSize: '11px', color: '#64748b', marginTop: '14px' }}>
          Synthetic demo data. All names, medicine regimens and sensor streams are generated for testing.
        </div>
      </section>

      {/* ======================================================== */}
      {/* CARELOOP CARE AGENTS SECTION (#care-agents)              */}
      {/* ======================================================== */}
      <section
        id="care-agents"
        style={{
          padding: '70px 48px',
          maxWidth: '1360px',
          margin: '0 auto',
          borderBottom: '1px solid #e2e8f0',
          background: '#fcfdfd',
        }}
      >
        <div style={{ textAlign: 'center', maxWidth: '780px', margin: '0 auto 40px' }}>
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '4px 12px',
              borderRadius: '12px',
              background: '#ecfdf5',
              color: '#059669',
              fontSize: '11px',
              fontWeight: 700,
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
              marginBottom: '12px',
            }}
          >
            CareLoop Care Agents
          </div>
          <h2 style={{ fontSize: '32px', fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em', marginBottom: '10px' }}>
            "Agents do the routine. People make the calls."
          </h2>
          <p style={{ fontSize: '15px', color: '#64748b', lineHeight: 1.6 }}>
            CareLoop pairs deterministic alert rules with six specialized clinical agents. The agents synthesize documents, prepare case briefs, draft shift handoffs, and manage routine check-ins inside strict physician-governed boundaries.
          </p>
        </div>

        {/* The 6 Agents Grid */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '20px', marginBottom: '40px' }}>
          {[
            {
              name: 'Papers Agent',
              role: 'Agentic RAG Assistant',
              desc: 'Answers routine recovery questions using strictly the patient’s hospital discharge papers, citing chunk IDs and abstaining when unprovided.',
              badge: 'Sourced Answers',
              color: '#0284c7',
              bg: '#f0f9ff'
            },
            {
              name: 'Case Prep Agent',
              role: 'Case Brief Synthesizer',
              desc: 'Prepares incoming alarms into structured case briefs with grounded facts, pre-identified unknowns, and fixed administrative next steps.',
              badge: 'Prepared Cases',
              color: '#059669',
              bg: '#ecfdf5'
            },
            {
              name: 'Call Notes Agent',
              role: '3-Click Documentation',
              desc: 'Drafts structured clinician notes, follow-up tasks, and patient messages from quick picks and nurse speech dictation.',
              badge: 'Paperwork Drafts',
              color: '#7c3aed',
              bg: '#f5f3ff'
            },
            {
              name: 'Outreach Agent',
              role: 'Adaptive Follow-Up Ladder',
              desc: 'Executes routine reminders and retry schedules, strictly observing quiet hours (22:00–07:00 IST), daily caps, and caregiver consent.',
              badge: 'Automated Limits',
              color: '#d97706',
              bg: '#fffbeb'
            },
            {
              name: 'Handoff Agent',
              role: 'Shift Synthesis & Fact Sheet',
              desc: 'Compiles deterministic patient fact sheets from SQL and drafts SBAR shift handoffs with zero subjective judgment words.',
              badge: 'Duty Handoff',
              color: '#0891b2',
              bg: '#ecfeff'
            },
            {
              name: 'Plan Agent',
              role: 'Recovery Plan Synthesis',
              desc: 'Drafts post-discharge recovery plans from discharge documents, reconciles active medicines, and activates only upon doctor approval.',
              badge: 'Doctor Approved',
              color: '#4338ca',
              bg: '#eef2ff'
            }
          ].map((agent) => (
            <div
              key={agent.name}
              style={{
                background: '#ffffff',
                border: '1px solid #e2e8f0',
                borderRadius: '12px',
                padding: '20px',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                boxShadow: '0 1px 3px rgba(0,0,0,0.05)'
              }}
            >
              <div>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '8px' }}>
                  <h3 style={{ fontSize: '16px', fontWeight: 800, margin: 0, color: '#0f172a' }}>{agent.name}</h3>
                  <span style={{ fontSize: '10px', fontWeight: 700, padding: '2px 8px', borderRadius: '6px', background: agent.bg, color: agent.color }}>
                    {agent.badge}
                  </span>
                </div>
                <div style={{ fontSize: '11px', fontWeight: 600, color: agent.color, marginBottom: '8px' }}>{agent.role}</div>
                <p style={{ fontSize: '12px', color: '#475569', lineHeight: 1.5, margin: 0 }}>{agent.desc}</p>
              </div>
            </div>
          ))}
        </div>

        {/* Autonomy Tiers & Safety Controls Card */}
        <div style={{
          background: '#ffffff',
          border: '1px solid #cbd5e1',
          borderRadius: '16px',
          padding: '24px 28px',
          display: 'grid',
          gridTemplateColumns: '1.2fr 0.8fr',
          gap: '24px',
          alignItems: 'center'
        }}>
          <div>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', color: '#0284c7', letterSpacing: '0.04em', marginBottom: '6px' }}>
              Autonomy Is Earned
            </div>
            <h3 style={{ fontSize: '18px', fontWeight: 800, margin: '0 0 10px 0', color: '#0f172a' }}>
              Four Safe Autonomy Levels & Full Human Controls
            </h3>
            <p style={{ fontSize: '13px', color: '#475569', lineHeight: 1.6, margin: '0 0 16px 0' }}>
              Every action defaults to safe tiers: <strong>Suggest</strong> (shadow mode only), <strong>Draft</strong> (requires clinician sign-off), <strong>Auto</strong> (runs inside limits), or <strong>Never</strong> (permanently blocked). Promotion between Shadow and Live is strictly reserved for physicians with full audit logging.
            </p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
              <span style={{ fontSize: '11px', fontWeight: 700, padding: '4px 10px', borderRadius: '6px', background: '#ecfdf5', color: '#065f46' }}>
                🛑 Kill Switch: Pause all agents with one switch
              </span>
              <span style={{ fontSize: '11px', fontWeight: 700, padding: '4px 10px', borderRadius: '6px', background: '#f0f9ff', color: '#0369a1' }}>
                👤 AI Help Switch: Patient opt-out at any time
              </span>
            </div>
          </div>

          <div style={{
            background: '#f8fafc',
            border: '1px solid #e2e8f0',
            borderRadius: '12px',
            padding: '18px',
            textAlign: 'center'
          }}>
            <div style={{ fontSize: '10px', fontWeight: 700, textTransform: 'uppercase', color: '#64748b', letterSpacing: '0.05em' }}>
              Replay Benchmark Result
            </div>
            <div style={{ fontSize: '28px', fontWeight: 900, color: '#0284c7', margin: '6px 0 2px' }}>
              -76.8% Steps
            </div>
            <div style={{ fontSize: '12px', fontWeight: 700, color: '#166534', marginBottom: '8px' }}>
              In a replay of 40 simulated events, human steps fell from 155 to 36
            </div>
            <div style={{ fontSize: '10px', color: '#64748b', fontStyle: 'italic' }}>
              Estimated from editable assumptions · ~2.2 hours saved per shift
            </div>
          </div>
        </div>

        <div style={{ textAlign: 'center', marginTop: '20px', fontSize: '11px', color: '#94a3b8' }}>
          Sample data. Not medical advice. · Synthetic-data prototype, not a medical device.
        </div>
      </section>

      {/* ======================================================== */}
      {/* 4. PLATFORM PRINCIPLE SECTION (#platform)                */}
      {/* ======================================================== */}
      <section
        id="platform"
        style={{
          padding: '70px 48px',
          maxWidth: '1360px',
          margin: '0 auto',
          borderBottom: '1px solid #e2e8f0',
        }}
      >
        <div style={{ textAlign: 'center', maxWidth: '720px', margin: '0 auto 40px' }}>
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '4px 12px',
              borderRadius: '12px',
              background: '#f0f9ff',
              color: '#0284c7',
              fontSize: '11px',
              fontWeight: 700,
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
              marginBottom: '12px',
            }}
          >
            Core Architecture
          </div>
          <h2 style={{ fontSize: '32px', fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em', marginBottom: '10px' }}>
            "The LLM talks. Rules decide. Humans act."
          </h2>
          <p style={{ fontSize: '15px', color: '#64748b', lineHeight: 1.6 }}>
            The LLM never raises, closes or changes a flag, task, limit or prescription. Deterministic rules detect problems; conversational AI explains; licensed clinicians decide.
          </p>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '20px' }}>
          {[
            {
              title: 'Rules Engine Safety',
              desc: 'Threshold breaches (SpO₂ < 94%, HR > 100) are evaluated purely in SQL triggers. The LLM has zero authority to flag.',
              tag: 'Deterministic',
              color: '#0284c7',
              bg: '#f0f9ff',
            },
            {
              title: 'Emergency Keyword Path',
              desc: 'Critical words (English and Hindi) are caught instantly by plain code and never wait for the LLM to complete.',
              tag: 'Zero Latency',
              color: '#dc2626',
              bg: '#fef2f2',
            },
            {
              title: 'Cited Assistant Papers',
              desc: 'Answers patient questions strictly from discharge documents, displaying clickable source chips and refusing dose changes.',
              tag: 'Grounded RAG',
              color: '#7c3aed',
              bg: '#f5f3ff',
            },
            {
              title: 'Tamper-Evident Audit',
              desc: 'Every dose confirmation, rule breach, SMS dispatch, nurse call, doctor approval and consent toggle is logged.',
              tag: 'Full Trace',
              color: '#059669',
              bg: '#ecfdf5',
            },
          ].map((item, idx) => (
            <div
              key={idx}
              style={{
                padding: '24px',
                borderRadius: '12px',
                border: '1px solid #e2e8f0',
                background: '#ffffff',
                boxShadow: '0 4px 6px -1px rgba(0, 0, 0, 0.05)',
              }}
            >
              <span
                style={{
                  display: 'inline-block',
                  fontSize: '10px',
                  fontWeight: 700,
                  color: item.color,
                  background: item.bg,
                  padding: '3px 8px',
                  borderRadius: '6px',
                  marginBottom: '14px',
                  textTransform: 'uppercase',
                }}
              >
                {item.tag}
              </span>
              <h3 style={{ fontSize: '17px', fontWeight: 700, color: '#0f172a', marginBottom: '8px' }}>
                {item.title}
              </h3>
              <p style={{ fontSize: '13px', color: '#64748b', lineHeight: 1.55 }}>
                {item.desc}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* ======================================================== */}
      {/* 5. FOUR ROLE CARDS (#roles)                              */}
      {/* ======================================================== */}
      <section
        id="roles"
        style={{
          padding: '70px 48px',
          maxWidth: '1360px',
          margin: '0 auto',
          borderBottom: '1px solid #e2e8f0',
          background: '#f8fafc',
        }}
      >
        <div style={{ textAlign: 'center', maxWidth: '720px', margin: '0 auto 40px' }}>
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '4px 12px',
              borderRadius: '12px',
              background: '#e0e7ff',
              color: '#4338ca',
              fontSize: '11px',
              fontWeight: 700,
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
              marginBottom: '12px',
            }}
          >
            Role Specialization
          </div>
          <h2 style={{ fontSize: '32px', fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em', marginBottom: '10px' }}>
            Four Synthetic Roles. Four Different Jobs.
          </h2>
          <p style={{ fontSize: '15px', color: '#64748b', lineHeight: 1.6 }}>
            Each card opens the sign-in form for a synthetic account. Enter its locally protected password; no password is built into the frontend.
          </p>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '22px' }}>
          {[
            {
              id: 'doctor',
              role: 'Doctor',
              name: 'DEMO DOCTOR - SYNTHETIC',
              pitch: 'Reviews the synthetic patient record and can provision a device.',
              firstScreen: 'Needs my decision',
              email: 'demo.doctor@careloop.invalid',
              accent: '#7c3aed',
              accentSoft: '#f5f3ff',
              route: '/doctor',
              IconComponent: IconStethoscope,
            },
            {
              id: 'nurse',
              role: 'Nurse',
              name: 'DEMO NURSE - SYNTHETIC',
              pitch: 'Reviews the assigned synthetic patient and exercises flag workflows.',
              firstScreen: 'My call list',
              email: 'demo.nurse@careloop.invalid',
              accent: '#0d9488',
              accentSoft: '#f0fdfa',
              route: '/nurse',
              IconComponent: IconNurse,
            },
            {
              id: 'patient',
              role: 'Patient',
              name: 'DEMO PATIENT - SYNTHETIC',
              pitch: 'Views the synthetic profile and raw sensor telemetry without clinical interpretation.',
              firstScreen: 'Home',
              email: 'demo.patient@careloop.invalid',
              accent: '#2563eb',
              accentSoft: '#eff6ff',
              route: '/patient',
              IconComponent: IconPatient,
            },
            {
              id: 'caregiver',
              role: 'Family Helper',
              name: 'DEMO CAREGIVER - SYNTHETIC',
              pitch: 'Views the consented synthetic family-support summary.',
              firstScreen: 'Today',
              email: 'demo.caregiver@careloop.invalid',
              accent: '#ea580c',
              accentSoft: '#fff7ed',
              route: '/family',
              IconComponent: IconCaregiver,
            },
          ].map((card) => {
            const RoleIcon = card.IconComponent;
            return (
              <div
                key={card.id}
                style={{
                  background: '#ffffff',
                  border: `1px solid #e2e8f0`,
                  borderTop: `4px solid ${card.accent}`,
                  borderRadius: '16px',
                  padding: '24px',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  boxShadow: '0 4px 6px -1px rgba(0, 0, 0, 0.05)',
                  transition: 'transform 0.15s ease, box-shadow 0.15s ease',
                }}
              >
                <div>
                  {/* Top Role Header */}
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '14px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <div
                        style={{
                          width: '32px',
                          height: '32px',
                          borderRadius: '8px',
                          background: card.accentSoft,
                          color: card.accent,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                        }}
                      >
                        <RoleIcon width={18} height={18} />
                      </div>
                      <div>
                        <div style={{ fontSize: '11px', fontWeight: 800, textTransform: 'uppercase', color: card.accent, letterSpacing: '0.04em' }}>
                          {card.role}
                        </div>
                        <div style={{ fontSize: '13px', fontWeight: 700, color: '#0f172a' }}>
                          {card.name}
                        </div>
                      </div>
                    </div>
                    <span
                      style={{
                        fontSize: '10px',
                        padding: '2px 8px',
                        borderRadius: '6px',
                        background: '#f1f5f9',
                        color: '#64748b',
                        fontWeight: 600,
                      }}
                    >
                      {card.firstScreen}
                    </span>
                  </div>

                  {/* Exact One-Line Pitch from Section 2.1 */}
                  <div
                    style={{
                      fontSize: '15px',
                      fontWeight: 800,
                      color: '#0f172a',
                      lineHeight: 1.4,
                      marginBottom: '16px',
                      minHeight: '44px',
                    }}
                  >
                    "{card.pitch}"
                  </div>

                  {/* Sign-in Details Box (Visible for Judges) */}
                  <div
                    style={{
                      background: '#f8fafc',
                      border: '1px solid #e2e8f0',
                      borderRadius: '8px',
                      padding: '10px 12px',
                      marginBottom: '20px',
                    }}
                  >
                    <div style={{ fontSize: '10px', color: '#94a3b8', fontWeight: 700, textTransform: 'uppercase', marginBottom: '2px' }}>
                      Synthetic sign-in account
                    </div>
                    <div style={{ fontSize: '12px', fontWeight: 600, color: '#0f172a', fontFamily: 'monospace' }}>
                      {card.email}
                    </div>
                    <div style={{ fontSize: '11px', color: '#64748b', marginTop: '2px' }}>
                      Password is protected locally and is not shown here.
                    </div>
                  </div>
                </div>

                {/* Direct Entry Button */}
                <button
                  type="button"
                  onClick={() => navigate(`/login?email=${encodeURIComponent(card.email)}`)}
                  style={{
                    width: '100%',
                    padding: '11px 16px',
                    borderRadius: '8px',
                    background: card.accent,
                    color: '#ffffff',
                    border: 'none',
                    fontSize: '13px',
                    fontWeight: 700,
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: '8px',
                    transition: 'opacity 0.15s ease',
                  }}
                  onMouseEnter={(e) => (e.currentTarget.style.opacity = '0.9')}
                  onMouseLeave={(e) => (e.currentTarget.style.opacity = '1.0')}
                >
                  <span>{`Sign in as ${card.role}`}</span>
                  <IconArrowRight width={14} height={14} />
                </button>
              </div>
            );
          })}
        </div>
      </section>

      {/* ======================================================== */}
      {/* 6. HOW A DAY WORKS STRIP (5 Chronological Steps)         */}
      {/* ======================================================== */}
      <section
        id="day-in-the-life"
        style={{
          padding: '70px 48px',
          maxWidth: '1360px',
          margin: '0 auto',
          borderBottom: '1px solid #e2e8f0',
        }}
      >
        <div style={{ textAlign: 'center', maxWidth: '720px', margin: '0 auto 40px' }}>
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '4px 12px',
              borderRadius: '12px',
              background: '#fef3c7',
              color: '#d97706',
              fontSize: '11px',
              fontWeight: 700,
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
              marginBottom: '12px',
            }}
          >
            Connected Patient Journey
          </div>
          <h2 style={{ fontSize: '32px', fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em', marginBottom: '10px' }}>
            How a Day Works
          </h2>
          <p style={{ fontSize: '15px', color: '#64748b', lineHeight: 1.6 }}>
            Five steps connect Aarav, Neha, Priya and Dr. Sharma when a real-world recovery event occurs.
          </p>
        </div>

        {/* 5-Step Horizontal Grid */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(5, 1fr)',
            gap: '16px',
          }}
        >
          {[
            {
              step: 'Step 1',
              title: 'Patient Guided Day',
              who: 'Aarav Patel (Patient)',
              desc: 'Reviews My plan extracted from discharge papers and completes voice or SMS check-in.',
              color: '#2563eb',
              bg: '#eff6ff',
            },
            {
              step: 'Step 2',
              title: 'Rounds & Sensor Readings',
              who: 'Background Automation & ESP32 Watch',
              desc: 'Rounds executes 24h schedule with explicit reasons; watch streams vitals, filters invalid noise, and reports possible falls.',
              color: '#0284c7',
              bg: '#f0f9ff',
            },
            {
              step: 'Step 3',
              title: 'Alert & Family Support',
              who: 'Neha Patel (Family)',
              desc: 'When vitals cross limits, Aarav sees a calm guidance banner. Neha receives SMS notice with Aarav’s explicit consent.',
              color: '#ea580c',
              bg: '#fff7ed',
            },
            {
              step: 'Step 4',
              title: 'Nurse Prioritized Queue',
              who: 'Priya Nair (Lead Nurse)',
              desc: 'Calls patient from prioritized queue, logs call notes, and starts follow-ups.',
              color: '#0d9488',
              bg: '#f0fdfa',
            },
            {
              step: 'Step 5',
              title: 'Doctor Decision & Approvals',
              who: 'Dr. Ananya Sharma (Attending)',
              desc: 'Approves drafted recovery plans with cited passages, reviews escalated flags, and signs clinical summaries.',
              color: '#7c3aed',
              bg: '#f5f3ff',
            },
          ].map((item, idx) => (
            <div
              key={idx}
              style={{
                background: '#ffffff',
                border: '1px solid #e2e8f0',
                borderRadius: '12px',
                padding: '20px 16px',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                position: 'relative',
              }}
            >
              <div>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '8px' }}>
                  <span
                    style={{
                      fontSize: '11px',
                      fontWeight: 800,
                      color: item.color,
                      background: item.bg,
                      padding: '3px 8px',
                      borderRadius: '6px',
                      textTransform: 'uppercase',
                    }}
                  >
                    {item.step}
                  </span>
                  <span style={{ fontSize: '11px', fontWeight: 700, color: '#94a3b8' }}>
                    0{idx + 1}
                  </span>
                </div>

                <div style={{ fontSize: '14px', fontWeight: 800, color: '#0f172a', marginBottom: '4px' }}>
                  {item.title}
                </div>

                <div style={{ fontSize: '11px', fontWeight: 700, color: item.color, marginBottom: '8px' }}>
                  {item.who}
                </div>

                <p style={{ fontSize: '12px', color: '#64748b', lineHeight: 1.5, margin: 0 }}>
                  {item.desc}
                </p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* ======================================================== */}
      {/* 7. SAFETY & PRIVACY STANDARDS (#transparency)            */}
      {/* ======================================================== */}
      <section
        id="transparency"
        style={{
          padding: '70px 48px',
          maxWidth: '1360px',
          margin: '0 auto',
        }}
      >
        <div style={{ textAlign: 'center', maxWidth: '720px', margin: '0 auto 40px' }}>
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '4px 12px',
              borderRadius: '12px',
              background: '#f3e8ff',
              color: '#7c3aed',
              fontSize: '11px',
              fontWeight: 700,
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
              marginBottom: '12px',
            }}
          >
            Safety Protocols
          </div>
          <h2 style={{ fontSize: '32px', fontWeight: 800, color: '#0f172a', letterSpacing: '-0.02em', marginBottom: '10px' }}>
            Safety and Privacy Principles
          </h2>
          <p style={{ fontSize: '15px', color: '#64748b', lineHeight: 1.6 }}>
            CareLoop is built on clear clinical safeguards. We make no unprovable outcome claims: no arbitrary accuracy percentages, no unverified guarantees, and no medical device classification.
          </p>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '20px' }}>
          <div style={{ padding: '24px', border: '1px solid #e2e8f0', borderRadius: '12px', background: '#ffffff' }}>
            <h4 style={{ fontSize: '16px', fontWeight: 700, color: '#0f172a', marginBottom: '8px' }}>
              Sample Data & Demo Scope
            </h4>
            <p style={{ fontSize: '13px', color: '#64748b', lineHeight: 1.6 }}>
              All 5 patients, discharge notes and vitals are synthetic sample records. CareLoop is an academic prototype for clinical handoffs and not a cleared medical device.
            </p>
          </div>

          <div style={{ padding: '24px', border: '1px solid #e2e8f0', borderRadius: '12px', background: '#ffffff' }}>
            <h4 style={{ fontSize: '16px', fontWeight: 700, color: '#0f172a', marginBottom: '8px' }}>
              Patient Consent Gating
            </h4>
            <p style={{ fontSize: '13px', color: '#64748b', lineHeight: 1.6 }}>
              The family helper sees only what the patient explicitly allowed. If the patient turns sharing off, family access is revoked immediately with a clear message.
            </p>
          </div>

          <div style={{ padding: '24px', border: '1px solid #e2e8f0', borderRadius: '12px', background: '#ffffff' }}>
            <h4 style={{ fontSize: '16px', fontWeight: 700, color: '#0f172a', marginBottom: '8px' }}>
              Doctor-Approved Rules
            </h4>
            <p style={{ fontSize: '13px', color: '#64748b', lineHeight: 1.6 }}>
              Every safety threshold (SpO₂ limit, HR bounds) is approved by Dr. Sharma. Proposed changes require physician sign-off before becoming active.
            </p>
          </div>
        </div>
      </section>

      {/* ======================================================== */}
      {/* 8. FOOTER WITH REQUIRED NOTE                             */}
      {/* ======================================================== */}
      <footer
        style={{
          background: '#0b1528',
          color: '#94a3b8',
          padding: '36px 48px',
          borderTop: '1px solid #1e293b',
          fontSize: '12px',
        }}
      >
        <div
          style={{
            maxWidth: '1360px',
            margin: '0 auto',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '16px',
          }}
        >
          <div>
            <span style={{ fontWeight: 700, color: '#ffffff' }}>CareLoop</span> — Follow-up after discharge
          </div>
          <div style={{ color: '#cbd5e1', fontWeight: 500 }}>
            Sample data. Not medical advice. Synthetic-data prototype, not a medical device.
          </div>
        </div>
      </footer>
    </div>
  );
}
