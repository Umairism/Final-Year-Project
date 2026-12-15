// API Configuration
const isDevelopment = import.meta.env.DEV;
const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim();
const configuredWsUrl = import.meta.env.VITE_WS_URL?.trim();

export const API_CONFIG = {
  baseUrl: (configuredApiBaseUrl || (isDevelopment
    ? 'http://localhost:5000/api/v1'
    : `${window.location.origin}/api/v1`)).replace(/\/+$/, ''),
  wsUrl: (configuredWsUrl || (isDevelopment
    ? 'ws://localhost:5000'
    : `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`)).replace(/\/+$/, ''),
  pollingInterval: Number(import.meta.env.VITE_POLLING_INTERVAL) || 5000,
  useMockData: import.meta.env.VITE_USE_MOCK_DATA === 'true',
};

// API Endpoints
export const API_ENDPOINTS = {
  authRegister: '/auth/register', authLogin: '/auth/login', authVerifyEmail: '/auth/verify-email', authResendVerification: '/auth/resend-verification', authMe: '/auth/me',
  // Patient endpoints
  patient: (id: string) => `/patients/${id}`,
  patientProfile: (id: string) => `/patients/${id}/profile`,
  aiProviders: '/ai/providers',
  patientAssistant: '/ai/patient-assistant',
  fusionRisk: (id: string) => `/patients/${id}/fusion_risk`,
  
  // Vitals endpoints
  vitals: (patientId: string) => `/patients/${patientId}/vitals`,
  latestVital: (patientId: string) => `/patients/${patientId}/vitals/latest`,
  vitalHistory: (patientId: string, minutes: number) => 
    `/patients/${patientId}/vitals/history?minutes=${minutes}`,
  
  // Alerts endpoints
  alerts: (patientId: string) => `/patients/${patientId}/alerts`,
  acknowledgeAlert: (alertId: string) => `/alerts/${alertId}/acknowledge`,
  dismissAlert: (alertId: string) => `/alerts/${alertId}/dismiss`,
  
  // Emergency
  emergency: (patientId: string) => `/patients/${patientId}/emergency`,
  
  // Device/IoT
  deviceStatus: (deviceId: string) => `/devices/${deviceId}/status`,
  deviceConnect: (deviceId: string) => `/devices/${deviceId}/connect`,
  deviceDisconnect: (deviceId: string) => `/devices/${deviceId}/disconnect`,
  patientDeviceSources: (patientId: string) => `/devices/patient/${patientId}/sources`,
  bp: (patientId: string) => `/patients/${patientId}/bp`,
  bpHistory: (patientId: string, limit: number) => `/patients/${patientId}/bp/history?limit=${limit}`,
};

// WebSocket Topics
export const WS_TOPICS = {
  vitals: (patientId: string) => `ws/patients/${patientId}`,
  alerts: (patientId: string) => `ws/patients/${patientId}`,
  device: (deviceId: string) => `ws/devices/${deviceId}`,
};
