describe('API base configuration', () => {
  const originalApiUrl = process.env.REACT_APP_API_URL;

  afterEach(() => {
    if (originalApiUrl === undefined) {
      delete process.env.REACT_APP_API_URL;
    } else {
      process.env.REACT_APP_API_URL = originalApiUrl;
    }
    jest.resetModules();
  });

  test('explicit API URL overrides the loopback demo default', () => {
    process.env.REACT_APP_API_URL = 'http://127.0.0.1:8001/';
    jest.resetModules();

    const { API_BASE } = require('./api');

    expect(API_BASE).toBe('http://127.0.0.1:8001');
  });

  test('local default targets the guarded CareLoop backend port', () => {
    delete process.env.REACT_APP_API_URL;
    jest.resetModules();

    const { API_BASE } = require('./api');

    expect(API_BASE).toBe('http://10.136.149.134:8001');
  });
});
