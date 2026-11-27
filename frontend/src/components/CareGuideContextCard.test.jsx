import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import CareGuideContextCard from './CareGuideContextCard';

describe('CareGuideContextCard', () => {
  let container;
  let root;

  beforeEach(() => {
    globalThis.IS_REACT_ACT_ENVIRONMENT = true;
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  test('clearly separates raw counts and experimental estimates', () => {
    act(() => {
      root.render(
        <CareGuideContextCard
          context={{
            context: {
              sensor_freshness: 'fresh',
              latest_sensor_at: '2026-11-23T11:58:00Z',
              device_status: 'seen_recently',
              device_last_seen_at: '2026-11-23T11:58:00Z',
              symptom_report_count: 1,
              latest_symptom_at: '2026-11-23T11:50:00Z',
              recorded_measurements: [],
              simulated_measurement_count: 0,
              latest_raw_sample: {
                ir_count: 90000,
                red_count: 85000,
                accel_x_raw: 20,
                accel_y_raw: -10,
                accel_z_raw: 16000,
              },
              experimental_estimates: {
                pulse_bpm: 76,
                spo2_percent: 97,
                quality: 'Estimate_Available',
              },
            },
          }}
          loading={false}
          error=""
          onRefresh={() => {}}
          lang="en"
        />
      );
    });

    expect(container.textContent).toContain('Raw hardware counts only');
    expect(container.textContent).toContain('IR 90000');
    expect(container.textContent).toContain('Experimental pulse 76 BPM');
    expect(container.textContent).toContain('Experimental SpO₂ 97%');
    expect(container.textContent).toContain('not clinically validated');
  });

  test('shows an honest empty state when no readings exist', () => {
    act(() => {
      root.render(
        <CareGuideContextCard
          context={{ context: { sensor_freshness: 'no_data', device_status: 'unknown', symptom_report_count: 0 } }}
          loading={false}
          error=""
          onRefresh={() => {}}
          lang="en"
        />
      );
    });

    expect(container.textContent).toContain('No recent data');
    expect(container.textContent).toContain('Care Guide does not diagnose');
    expect(container.textContent).not.toContain('BPM ·');
  });

  test('keeps guidance usable when context loading fails', () => {
    act(() => {
      root.render(
        <CareGuideContextCard context={null} loading={false} error="context_unavailable" onRefresh={() => {}} lang="en" />
      );
    });

    expect(container.textContent).toContain('Recent context is unavailable');
    expect(container.textContent).toContain('You can still ask general questions');
  });

  test('does not present unavailable symptom data as zero check-ins', () => {
    act(() => {
      root.render(
        <CareGuideContextCard
          context={{ context: { sensor_freshness: 'unavailable', device_status: 'unknown', symptom_report_count: 0, sources: { patient_symptoms: 'unavailable' } } }}
          loading={false}
          error=""
          onRefresh={() => {}}
          lang="en"
        />
      );
    });

    expect(container.textContent).toContain('Symptom check-ins');
    expect(container.textContent).toContain('Unavailable');
    expect(container.textContent).not.toContain('0 in the last 7 days');
    expect(container.textContent).toContain('Sensor data');
  });
});
