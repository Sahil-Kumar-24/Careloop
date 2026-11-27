import React, { useEffect, useRef, useState } from 'react';
import { getUser, setToken, setUser } from '../services/api';
import {
  IconStethoscope,
  IconNurse,
  IconPatient,
  IconCaregiver,
  IconChevronDown,
  IconCheck,
  IconShieldCheck,
} from './Icons';

const DEMO_WORKSPACES = [
  {
    role: 'Doctor',
    title: 'Synthetic Doctor',
    name: 'DEMO DOCTOR - SYNTHETIC',
    email: 'demo.doctor@careloop.invalid',
    route: '/doctor',
    color: '#7c3aed',
    Icon: IconStethoscope,
  },
  {
    role: 'Nurse',
    title: 'Synthetic Nurse',
    name: 'DEMO NURSE - SYNTHETIC',
    email: 'demo.nurse@careloop.invalid',
    route: '/nurse',
    color: 'var(--accent-blue)',
    Icon: IconNurse,
  },
  {
    role: 'Patient',
    title: 'Synthetic Patient',
    name: 'DEMO PATIENT - SYNTHETIC',
    email: 'demo.patient@careloop.invalid',
    route: '/patient',
    color: 'var(--accent-teal)',
    Icon: IconPatient,
  },
  {
    role: 'Caregiver',
    title: 'Synthetic Family Helper',
    name: 'DEMO CAREGIVER - SYNTHETIC',
    email: 'demo.caregiver@careloop.invalid',
    route: '/family',
    color: 'var(--warning-amber)',
    Icon: IconCaregiver,
  },
];

export default function SwitchDemoWorkspace({ currentUser }) {
  const [isOpen, setIsOpen] = useState(false);
  const menuRef = useRef(null);
  const activeUser = currentUser || getUser() || {};
  const activeWorkspace = DEMO_WORKSPACES.find((workspace) => workspace.role === activeUser.role) || DEMO_WORKSPACES[2];
  const ActiveIcon = activeWorkspace.Icon;

  useEffect(() => {
    const closeOnOutsideClick = (event) => {
      if (menuRef.current && !menuRef.current.contains(event.target)) setIsOpen(false);
    };
    document.addEventListener('mousedown', closeOnOutsideClick);
    return () => document.removeEventListener('mousedown', closeOnOutsideClick);
  }, []);

  const selectWorkspace = (workspace) => {
    if (workspace.email === activeUser.email) {
      setIsOpen(false);
      return;
    }
    // Changing identity always returns to real credential entry; the UI never auto-logs in.
    setToken(null);
    setUser(null);
    window.location.href = `/login?email=${encodeURIComponent(workspace.email)}`;
  };

  return (
    <div ref={menuRef} style={{ display: 'flex', alignItems: 'center', position: 'relative' }}>
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((open) => !open)}
        style={{
          display: 'flex', alignItems: 'center', gap: '9px', padding: '5px 12px 5px 6px',
          borderRadius: '24px', border: '1px solid var(--border-subtle)',
          background: 'var(--bg-card, #fff)', color: 'var(--text-primary, #0f172a)', cursor: 'pointer',
        }}
      >
        <span style={{ display: 'grid', placeItems: 'center', width: '29px', height: '29px', borderRadius: '50%', color: '#fff', background: activeWorkspace.color }}>
          <ActiveIcon width={15} height={15} />
        </span>
        <span style={{ textAlign: 'left' }}>
          <span style={{ display: 'block', fontSize: '10px', color: 'var(--text-muted)', fontWeight: 700, textTransform: 'uppercase' }}>Signed in</span>
          <span style={{ display: 'block', fontSize: '12px', fontWeight: 700 }}>{activeWorkspace.title}</span>
        </span>
        <IconChevronDown width={14} height={14} />
      </button>

      {isOpen && (
        <div role="menu" style={{
          position: 'absolute', top: 'calc(100% + 8px)', right: 0, zIndex: 1000,
          width: 'min(340px, calc(100vw - 24px))', padding: '10px', borderRadius: '12px',
          background: 'var(--bg-card, #fff)', border: '1px solid var(--border-subtle)',
          boxShadow: '0 14px 40px rgba(15, 23, 42, 0.18)',
        }}>
          <div style={{ padding: '5px 8px 9px', fontSize: '10px', fontWeight: 800, color: 'var(--text-muted)', textTransform: 'uppercase' }}>
            Synthetic workspaces
          </div>
          {DEMO_WORKSPACES.map((workspace) => {
            const WorkspaceIcon = workspace.Icon;
            const isCurrent = workspace.role === activeWorkspace.role;
            return (
              <button
                key={workspace.role}
                type="button"
                role="menuitem"
                onClick={() => selectWorkspace(workspace)}
                style={{
                  width: '100%', display: 'flex', alignItems: 'center', gap: '10px', padding: '9px 8px',
                  border: 0, borderRadius: '8px', background: isCurrent ? 'var(--bg-surface, #f1f5f9)' : 'transparent',
                  color: 'var(--text-primary, #0f172a)', textAlign: 'left', cursor: 'pointer',
                }}
              >
                <span style={{ display: 'grid', placeItems: 'center', width: '30px', height: '30px', borderRadius: '8px', color: '#fff', background: workspace.color }}>
                  <WorkspaceIcon width={15} height={15} />
                </span>
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'block', fontSize: '12px', fontWeight: 700 }}>{workspace.title}</span>
                  <span style={{ display: 'block', overflow: 'hidden', color: 'var(--text-muted)', fontSize: '10px', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{workspace.email}</span>
                </span>
                {isCurrent && <IconCheck width={15} height={15} />}
              </button>
            );
          })}
          <div style={{ display: 'flex', gap: '6px', alignItems: 'center', marginTop: '7px', padding: '8px', borderTop: '1px solid var(--border-subtle)', color: 'var(--text-muted)', fontSize: '10px' }}>
            <IconShieldCheck width={12} height={12} />
            <span>Switching roles signs out and asks for that account's password.</span>
          </div>
        </div>
      )}
    </div>
  );
}
