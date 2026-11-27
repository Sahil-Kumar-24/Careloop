import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import RawSensorMonitor from './RawSensorMonitor';
import { getMyRawSensorReadings, getStaffPatientRawSensorReadings } from '../services/api';

jest.mock('../services/api', () => ({
  getMyRawSensorReadings: jest.fn(),
  getStaffPatientRawSensorReadings: jest.fn(),
}));

jest.mock('react-router-dom', () => {
  const ReactForRouter = require('react');
  return {
    Link: ({ children, to, ...props }) => ReactForRouter.createElement('a', { ...props, href: to }, children),
  };
}, { virtual: true });

jest.mock('recharts', () => {
  const ReactForChart = require('react');
  const Container = ({ children }) => ReactForChart.createElement('div', null, children);
  const Chart = ({ children }) => ReactForChart.createElement('div', null, children);
  const Empty = () => null;
  return {
    CartesianGrid: Empty,
    Legend: Empty,
    Line: Empty,
    LineChart: Chart,
    ResponsiveContainer: Container,
    Tooltip: Empty,
    XAxis: Empty,
    YAxis: Empty,
  };
});

describe('RawSensorMonitor', () => {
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
    jest.clearAllMocks();
  });

  test('shows the last real stored estimates with stale timestamps while the newest window reports no contact', async () => {
    const now = Date.now();
    const isoAt = (ageMs) => new Date(now - ageMs).toISOString();
    getMyRawSensorReadings.mockResolvedValue({
      readings: [{
        raw_reading_id: 900,
        device_id: 'CL-ESP32-DEMO-01',
        measured_at_utc: isoAt(1000),
        received_at_utc: isoAt(500),
        ir_count: 1330,
        red_count: 1414,
        accel_x_raw: 2120,
        accel_y_raw: 15748,
        accel_z_raw: -632,
        ppg_sample_count: 100,
        ppg_sample_rate_hz: 25,
        ppg_quality_status: 'No_Contact',
        experimental_pulse_bpm: null,
        experimental_spo2_percent: null,
      }],
      latest_valid_estimates: [
        {
          raw_reading_id: 700,
          device_id: 'CL-ESP32-DEMO-01',
          measured_at_utc: isoAt(60 * 60 * 1000),
          received_at_utc: isoAt(60 * 60 * 1000 - 2000),
          estimate_metric: 'pulse',
          estimate_value: 75,
          ppg_quality_status: 'Estimate_Available',
        },
        {
          raw_reading_id: 700,
          device_id: 'CL-ESP32-DEMO-01',
          measured_at_utc: isoAt(60 * 60 * 1000),
          received_at_utc: isoAt(60 * 60 * 1000 - 2000),
          estimate_metric: 'spo2',
          estimate_value: 100,
          ppg_quality_status: 'Estimate_Available',
        },
      ],
    });

    await act(async () => {
      root.render(<RawSensorMonitor user={{ name: 'Synthetic Patient' }} />);
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(getMyRawSensorReadings).toHaveBeenCalledWith(120);
    expect(getStaffPatientRawSensorReadings).not.toHaveBeenCalled();
    expect(container.textContent).toContain('MAX30102 IR count');
    expect(container.textContent).toContain('1330');
    expect(container.textContent).toContain('No finger contact detected');
    expect(container.textContent).toContain('Last valid experimental pulse estimate');
    expect(container.textContent).toContain('Last valid experimental SpO₂ estimate');
    expect(container.textContent).toContain('75');
    expect(container.textContent).toContain('100');
    expect(container.textContent.match(/STALE stored estimate/g)).toHaveLength(2);
    expect(container.textContent).toContain('RECEIVING DATA');
  });

  test('displays UTC API timestamps in Indian Standard Time without changing the source timestamp', async () => {
    getMyRawSensorReadings.mockResolvedValue({
      readings: [{
        raw_reading_id: 901,
        device_id: 'CL-ESP32-DEMO-01',
        measured_at_utc: '2026-01-01T00:00:00Z',
        received_at_utc: '2026-01-01T00:00:00Z',
        ir_count: 1200,
        red_count: 1250,
        ppg_quality_status: 'No_Contact',
        experimental_pulse_bpm: null,
        experimental_spo2_percent: null,
      }],
      latest_valid_estimates: [],
    });

    await act(async () => {
      root.render(<RawSensorMonitor user={{ name: 'Synthetic Patient' }} />);
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(container.textContent).toContain('01 Jan 2026, 05:30:00 IST');
    expect(container.textContent).not.toContain(' UTC');
  });
});
