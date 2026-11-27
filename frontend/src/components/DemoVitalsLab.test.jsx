import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import DemoVitalsLab from './DemoVitalsLab';

describe('DemoVitalsLab', () => {
  let container;
  let root;

  beforeEach(() => {
    globalThis.IS_REACT_ACT_ENVIRONMENT = true;
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
    act(() => root.render(<DemoVitalsLab />));
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  const click = (label) => {
    const button = [...container.querySelectorAll('button')].find((candidate) => candidate.textContent.trim() === label);
    if (!button) throw new Error(`Missing button: ${label}`);
    act(() => button.click());
  };

  test('threshold scenario creates a labelled local demo alert', () => {
    click('Low heart rate');

    expect(container.textContent).toContain('DEMO MODE · SYNTHETIC SENSOR SCENARIOS');
    expect(container.textContent).toContain('LOW HEART RATE');
    expect(container.textContent).toContain('Sample 48 bpm');
    expect(container.textContent).toContain('DEMO ALERT STARTED');
    expect(container.textContent).toContain('nothing is persisted');
  });

  test('repeated active condition is deduplicated and normal sample records recovery', () => {
    click('Low heart rate');
    click('Low heart rate');
    expect(container.textContent.match(/DEMO ALERT STARTED/g)).toHaveLength(1);

    click('Recover to normal');
    expect(container.textContent).toContain('0 ACTIVE');
    expect(container.textContent).toContain('DEMO CONDITION RECOVERED');
  });

  test('no contact, disconnect, and invalid samples suppress estimates and alerts', () => {
    click('No finger detected');
    expect(container.textContent).toContain('NO FINGER DETECTED');
    expect(container.textContent).toContain('No vital estimate is shown');
    expect(container.textContent).toContain('0 ACTIVE');

    click('Device disconnected');
    expect(container.textContent).toContain('DEVICE DISCONNECTED');

    click('Invalid readings');
    expect(container.textContent).toContain('INVALID / UNUSABLE SAMPLE');
    expect(container.textContent).toContain('The invalid sample was rejected');
    expect(container.textContent).toContain('0 ACTIVE');
  });
});
