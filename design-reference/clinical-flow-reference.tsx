import React, { useState, useEffect } from 'react';
import {
  Shield,
  Lock,
  CheckCircle2,
  ArrowRight,
  ChevronRight,
  Activity,
  Cpu,
  Server,
  FileCheck,
  ExternalLink,
  EyeOff,
  Radio,
  Zap,
  Terminal,
  AlertTriangle,
  RotateCcw
} from 'lucide-react';

export default function App() {
  // Navigation Flow State
  // 'private-window' | 'landing' | 'signin' | 'preview-pipeline'
  const [currentStep, setCurrentStep] = useState('private-window');

  // Private Window Telemetry Checks
  const [securityChecks, setSecurityChecks] = useState({
    memorySandboxed: false,
    zeroCacheVerified: false,
    tlsHandshake: false,
    hardwareNodePaired: false,
  });
  const [sessionKey, setSessionKey] = useState('');
  const [isInitializing, setIsInitializing] = useState(true);

  // Sign-in Form State (Preview transition)
  const [clinicianId, setClinicianId] = useState('dr.umair@healsense.med');
  const [accessCode, setAccessCode] = useState('••••••••••••');
  const [authStage, setAuthStage] = useState('idle'); // 'idle' | 'authorizing' | 'success'

  // Initialize Private Window security pipeline
  useEffect(() => {
    if (currentStep === 'private-window') {
      setIsInitializing(true);
      setSecurityChecks({
        memorySandboxed: false,
        zeroCacheVerified: false,
        tlsHandshake: false,
        hardwareNodePaired: false,
      });

      // Generate ephemeral cryptographic session token
      const randToken = 'HS-SEC-' + Math.random().toString(36).substring(2, 7).toUpperCase() + '-' + Date.now().toString().slice(-4);
      setSessionKey(randToken);

      const t1 = setTimeout(() => setSecurityChecks(prev => ({ ...prev, memorySandboxed: true })), 350);
      const t2 = setTimeout(() => setSecurityChecks(prev => ({ ...prev, zeroCacheVerified: true })), 750);
      const t3 = setTimeout(() => setSecurityChecks(prev => ({ ...prev, tlsHandshake: true })), 1150);
      const t4 = setTimeout(() => {
        setSecurityChecks(prev => ({ ...prev, hardwareNodePaired: true }));
        setIsInitializing(false);
      }, 1600);

      return () => {
        clearTimeout(t1);
        clearTimeout(t2);
        clearTimeout(t3);
        clearTimeout(t4);
      };
    }
  }, [currentStep]);

  const handleSignInSubmit = (e) => {
    e.preventDefault();
    setAuthStage('authorizing');
    setTimeout(() => {
      setAuthStage('success');
    }, 1200);
  };

  return (
    <div className="min-h-screen bg-[#0B0F15] text-[#E4E4E7] font-sans antialiased selection:bg-[#1E293B] selection:text-white flex flex-col justify-between">

      {/* ─────────────────────────────────────────────────────────────
          PERSISTENT PIPELINE FLOW ORCHESTRATOR (Always Accessible)
      ────────────────────────────────────────────────────────────── */}
      <aside className="sticky top-0 z-50 bg-[#0B0F15]/90 backdrop-blur-md border-b border-white/[0.07] px-4 py-2.5 text-xs font-mono">
        <div className="max-w-6xl mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-[11px] text-zinc-400">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>
            <span className="tracking-wider uppercase text-zinc-300 font-semibold">User Flow Path:</span>
          </div>

          {/* Interactive Steps Ticker */}
          <div className="flex items-center gap-1.5 text-[11px] overflow-x-auto py-1">
            <button
              onClick={() => setCurrentStep('private-window')}
              className={`px-2 py-0.5 rounded transition-all flex items-center gap-1 ${
                currentStep === 'private-window'
                  ? 'bg-white/10 text-white font-medium shadow-sm border border-white/10'
                  : 'text-zinc-400 hover:text-zinc-200'
              }`}
            >
              <EyeOff className="w-3 h-3" />
              <span>1. Private Window</span>
            </button>
            <span className="text-zinc-600">/</span>

            <button
              onClick={() => setCurrentStep('landing')}
              className={`px-2 py-0.5 rounded transition-all flex items-center gap-1 ${
                currentStep === 'landing'
                  ? 'bg-white/10 text-white font-medium shadow-sm border border-white/10'
                  : 'text-zinc-400 hover:text-zinc-200'
              }`}
            >
              <span>2. Landing</span>
            </button>
            <span className="text-zinc-600">/</span>

            <button
              onClick={() => setCurrentStep('signin')}
              className={`px-2 py-0.5 rounded transition-all flex items-center gap-1 ${
                currentStep === 'signin'
                  ? 'bg-white/10 text-white font-medium shadow-sm border border-white/10'
                  : 'text-zinc-400 hover:text-zinc-200'
              }`}
            >
              <Lock className="w-3 h-3" />
              <span>3. Sign In</span>
            </button>
            <span className="text-zinc-600">/</span>

            {/* Pipeline references as requested */}
            <span className="text-zinc-500 px-1">4. Telemetry Dashboard</span>
            <span className="text-zinc-600">/</span>
            <span className="text-zinc-500 px-1">5. 3D Specimen Cockpit</span>
            <span className="text-zinc-600">/</span>
            <span className="text-zinc-500 px-1">6. Hypoxia Simulation</span>
            <span className="text-zinc-600">/</span>
            <span className="text-zinc-500 px-1">7. Return to Live</span>
          </div>

          <div className="hidden sm:flex items-center gap-3 text-[11px] text-zinc-400">
            <span>EDGE NODE: <span className="text-zinc-200">ESP32-CORE-0</span></span>
            <span className="text-zinc-700">•</span>
            <span>LATENCY: <span className="text-emerald-400">14ms</span></span>
          </div>
        </div>
      </aside>

      {/* ─────────────────────────────────────────────────────────────
          VIEW 1: PRIVATE WINDOW (Zero-Trace Interstitial Gateway)
      ────────────────────────────────────────────────────────────── */}
      {currentStep === 'private-window' && (
        <main className="flex-1 max-w-2xl mx-auto w-full px-6 py-16 flex flex-col justify-center animate-fadeIn">

          {/* Header & Badging */}
          <div className="flex items-center justify-between border-b border-white/[0.08] pb-4 mb-8">
            <div className="flex items-center gap-2.5">
              <div className="w-7 h-7 rounded bg-[#161D29] border border-white/10 flex items-center justify-center">
                <Shield className="w-3.5 h-3.5 text-zinc-300" />
              </div>
              <span className="text-xs font-semibold uppercase tracking-wider text-white">HealSense</span>
              <span className="text-[11px] font-mono text-zinc-500 pl-2 border-l border-white/10">PRE-FLIGHT SESSION</span>
            </div>

            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-zinc-800/80 border border-white/[0.06] text-zinc-300">
              EPHEMERAL PROTOCOL 4.2
            </span>
          </div>

          {/* Core Interstitial Message */}
          <div className="space-y-4 mb-8">
            <h1 className="text-2xl sm:text-3xl font-medium tracking-tight text-white leading-snug">
              Encrypted Private Corridor
            </h1>
            <p className="text-sm text-zinc-400 leading-relaxed font-normal">
              You are accessing an ephemeral clinical workstation session. In adherence to strict medical data sanitization standards, no telemetry buffers, ECG waveforms, or patient identifiers will be committed to non-volatile local storage.
            </p>
          </div>

          {/* Pre-flight Technical Checklist */}
          <div className="p-4 rounded-md bg-[#111722] border border-white/[0.08] font-mono text-xs space-y-3 mb-8">
            <div className="text-[10px] uppercase text-zinc-500 tracking-wider font-semibold border-b border-white/[0.06] pb-2">
              Diagnostic & Sandboxing Verification
            </div>

            <div className="flex items-center justify-between text-zinc-300">
              <span className="flex items-center gap-2">
                <span className={`w-1.5 h-1.5 rounded-full ${securityChecks.memorySandboxed ? 'bg-emerald-400' : 'bg-amber-400 animate-pulse'}`}></span>
                Volatile RAM sandboxing allocated
              </span>
              <span className="text-zinc-500">{securityChecks.memorySandboxed ? 'ISOLATED' : 'PROVISIONING'}</span>
            </div>

            <div className="flex items-center justify-between text-zinc-300">
              <span className="flex items-center gap-2">
                <span className={`w-1.5 h-1.5 rounded-full ${securityChecks.zeroCacheVerified ? 'bg-emerald-400' : 'bg-amber-400 animate-pulse'}`}></span>
                Zero-cache service worker disarmed
              </span>
              <span className="text-zinc-500">{securityChecks.zeroCacheVerified ? 'VERIFIED' : 'PENDING'}</span>
            </div>

            <div className="flex items-center justify-between text-zinc-300">
              <span className="flex items-center gap-2">
                <span className={`w-1.5 h-1.5 rounded-full ${securityChecks.tlsHandshake ? 'bg-emerald-400' : 'bg-amber-400 animate-pulse'}`}></span>
                WebSocket duplex TLS 1.3 handshake
              </span>
              <span className="text-zinc-500">{securityChecks.tlsHandshake ? 'READY (<20ms)' : 'NEGOTIATING'}</span>
            </div>

            <div className="flex items-center justify-between text-zinc-300">
              <span className="flex items-center gap-2">
                <span className={`w-1.5 h-1.5 rounded-full ${securityChecks.hardwareNodePaired ? 'bg-emerald-400' : 'bg-amber-400 animate-pulse'}`}></span>
                ESP32 telemetry interrupt beacon
              </span>
              <span className="text-zinc-500">{securityChecks.hardwareNodePaired ? 'SYNCED [400Hz]' : 'POLLING'}</span>
            </div>

            <div className="pt-2 border-t border-white/[0.06] flex items-center justify-between text-[11px] text-zinc-500">
              <span>SESSION TOKEN:</span>
              <span className="text-zinc-300 font-semibold">{sessionKey || 'GENERATING...'}</span>
            </div>
          </div>

          {/* Action Row */}
          <div className="flex flex-col sm:flex-row items-center gap-3">
            <button
              onClick={() => setCurrentStep('landing')}
              disabled={isInitializing}
              className={`w-full sm:w-auto px-5 py-2.5 rounded-md text-xs font-semibold transition-all flex items-center justify-center gap-2 ${
                isInitializing
                  ? 'bg-zinc-800 text-zinc-500 cursor-not-allowed'
                  : 'bg-white text-black hover:bg-zinc-200'
              }`}
            >
              <span>Accept & Enter Public Landing</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>

            <button
              onClick={() => setCurrentStep('signin')}
              disabled={isInitializing}
              className="w-full sm:w-auto px-4 py-2.5 rounded-md border border-white/10 bg-white/[0.03] text-zinc-300 hover:bg-white/[0.06] text-xs font-medium transition-colors flex items-center justify-center gap-2"
            >
              <span>Skip Directly to Sign In</span>
              <Lock className="w-3 h-3 text-zinc-400" />
            </button>
          </div>

          <div className="mt-8 text-[11px] text-zinc-500 font-mono flex items-center gap-2">
            <CheckCircle2 className="w-3.5 h-3.5 text-zinc-400" />
            <span>Encrypted telemetry session expires upon tab closure.</span>
          </div>

        </main>
      )}

      {/* ─────────────────────────────────────────────────────────────
          VIEW 2: MINIMALIST CLINICAL LANDING PAGE
      ────────────────────────────────────────────────────────────── */}
      {currentStep === 'landing' && (
        <div className="flex-1 flex flex-col justify-between animate-fadeIn">

          {/* Institutional Minimalist Top Nav */}
          <header className="max-w-6xl mx-auto w-full px-6 py-6 flex items-center justify-between border-b border-white/[0.08]">
            <div className="flex items-center gap-3">
              <div className="w-7 h-7 rounded bg-[#161D29] border border-white/10 flex items-center justify-center">
                <Activity className="w-3.5 h-3.5 text-zinc-200" />
              </div>
              <span className="font-semibold text-sm tracking-tight text-white uppercase">HealSense</span>
              <span className="text-[10px] text-zinc-500 font-mono tracking-widest pl-2 border-l border-white/10">CLINICAL TELEMETRY</span>
            </div>

            <nav className="hidden md:flex items-center gap-8 text-xs text-zinc-400">
              <a href="#pipeline" className="hover:text-zinc-200 transition-colors">Safety Pipeline</a>
              <a href="#architecture" className="hover:text-zinc-200 transition-colors">Edge Hardware</a>
              <a href="#validation" className="hover:text-zinc-200 transition-colors">Protocol Integrity</a>
            </nav>

            <div className="flex items-center gap-3">
              <button
                onClick={() => setCurrentStep('signin')}
                className="text-xs px-3.5 py-1.5 rounded-md bg-white text-black font-semibold hover:bg-zinc-200 transition-colors flex items-center gap-1.5"
              >
                <span>Clinician Access</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </header>

          {/* Hero Section */}
          <section className="max-w-4xl mx-auto w-full px-6 pt-16 pb-12">
            <div className="space-y-6">

              <div className="inline-flex items-center gap-2 text-xs font-mono text-zinc-400 bg-[#111722] px-3 py-1 rounded border border-white/[0.08]">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>
                <span>SYSTEM VALIDATED // ISO 13485 REF CORRIDOR</span>
              </div>

              <h1 className="text-3xl sm:text-5xl font-medium tracking-tight text-white leading-[1.18]">
                Continuous biometrics at the edge. Deterministic safety at the patient.
              </h1>

              <p className="text-base sm:text-lg text-zinc-400 leading-relaxed font-normal max-w-2xl">
                A dual-core embedded monitoring suite pairing optical pulse and contactless infrared thermometry with a prioritized hard-rule arbiter, guaranteeing immediate clinical override prior to neural risk classification.
              </p>

              {/* Action Buttons */}
              <div className="flex flex-wrap items-center gap-3 pt-2">
                <button
                  onClick={() => setCurrentStep('signin')}
                  className="px-5 py-2.5 rounded-md bg-white text-black text-xs font-semibold hover:bg-zinc-200 transition-colors flex items-center gap-2"
                >
                  <span>Launch Telemetry Session</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => setCurrentStep('private-window')}
                  className="px-4 py-2.5 rounded-md border border-white/10 bg-white/[0.02] text-xs font-medium text-zinc-300 hover:bg-white/[0.05] transition-colors flex items-center gap-2"
                >
                  <EyeOff className="w-3 h-3 text-zinc-400" />
                  <span>Review Ephemeral Sandbox</span>
                </button>
              </div>

            </div>

            {/* Tactile Restrained ECG Waveform Strip */}
            <div className="mt-12 p-5 rounded-lg bg-[#101622] border border-white/[0.08] font-mono">
              <div className="flex items-center justify-between text-xs text-zinc-400 mb-3 border-b border-white/[0.06] pb-2">
                <div className="flex items-center gap-2">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>
                  <span className="text-zinc-200 font-medium">ECG LEAD II & PULSE WAVEFORM (CALIBRATED)</span>
                </div>
                <span className="text-[11px] text-zinc-500">SAMPLING: 400 HZ • DUAL-CORE ISR</span>
              </div>

              {/* Restrained SVG Waveform (Calculated QRS complex + dicrotic pulse) */}
              <div className="h-20 w-full overflow-hidden flex items-center">
                <svg className="w-full h-16 stroke-current text-emerald-400/80" viewBox="0 0 1000 80" fill="none">
                  {/* Subtle Grid Lines */}
                  <line x1="0" y1="40" x2="1000" y2="40" stroke="rgba(255,255,255,0.05)" strokeDasharray="4 4" />
                  <line x1="0" y1="15" x2="1000" y2="15" stroke="rgba(255,255,255,0.03)" />
                  <line x1="0" y1="65" x2="1000" y2="65" stroke="rgba(255,255,255,0.03)" />

                  {/* Periodic clean medical ECG path */}
                  <path
                    d="
                      M 0 40 L 40 40
                      Q 50 35 60 40
                      L 75 40
                      L 80 44
                      L 90 8
                      L 98 56
                      L 104 40
                      L 125 40
                      Q 140 28 155 40
                      L 220 40
                      Q 230 35 240 40
                      L 255 40
                      L 260 44
                      L 270 8
                      L 278 56
                      L 284 40
                      L 305 40
                      Q 320 28 335 40
                      L 400 40
                      Q 410 35 420 40
                      L 435 40
                      L 440 44
                      L 450 8
                      L 458 56
                      L 464 40
                      L 485 40
                      Q 500 28 515 40
                      L 580 40
                      Q 590 35 600 40
                      L 615 40
                      L 620 44
                      L 630 8
                      L 638 56
                      L 644 40
                      L 665 40
                      Q 680 28 695 40
                      L 760 40
                      Q 770 35 780 40
                      L 795 40
                      L 800 44
                      L 810 8
                      L 818 56
                      L 824 40
                      L 845 40
                      Q 860 28 875 40
                      L 1000 40
                    "
                    strokeWidth="1.6"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </div>

              {/* Micro telemetry indicators */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-3 pt-3 border-t border-white/[0.06] text-xs">
                <div>
                  <span className="text-[10px] text-zinc-500 uppercase block">Continuous Pulse</span>
                  <span className="text-sm font-semibold text-white">72 <span className="text-zinc-500 text-[10px]">BPM</span></span>
                </div>
                <div>
                  <span className="text-[10px] text-zinc-500 uppercase block">Oxygen Saturation</span>
                  <span className="text-sm font-semibold text-white">98 <span className="text-zinc-500 text-[10px]">% SpO₂</span></span>
                </div>
                <div>
                  <span className="text-[10px] text-zinc-500 uppercase block">Surface Temp</span>
                  <span className="text-sm font-semibold text-white">36.7 <span className="text-zinc-500 text-[10px]">°C</span></span>
                </div>
                <div>
                  <span className="text-[10px] text-zinc-500 uppercase block">Override Status</span>
                  <span className="text-xs font-semibold text-emerald-400">CORRIDOR NOMINAL</span>
                </div>
              </div>

            </div>
          </section>

          {/* Section: Clinical Architecture (3-Column Narrative) */}
          <section id="pipeline" className="max-w-4xl mx-auto w-full px-6 py-12 border-t border-white/[0.08]">
            <div className="mb-8">
              <span className="text-xs font-mono text-zinc-500 uppercase tracking-wider block mb-1">01 // Architectural Safety Guarantee</span>
              <h2 className="text-xl font-medium text-white tracking-tight">Three-Tiered Diagnostic Arbitration</h2>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-5">

              <div className="p-4 rounded-lg bg-[#111722] border border-white/[0.07] flex flex-col justify-between">
                <div>
                  <div className="w-6 h-6 rounded bg-zinc-800 border border-white/10 flex items-center justify-center mb-3">
                    <Cpu className="w-3.5 h-3.5 text-zinc-300" />
                  </div>
                  <h3 className="text-xs font-semibold text-white uppercase tracking-wider mb-1.5">1. Hardware Edge Polling</h3>
                  <p className="text-xs text-zinc-400 leading-relaxed font-normal">
                    MAX30102 pulse oximeter & MLX90614 thermopile sampled across dual I2C buses with FreeRTOS priority interrupts, pruning optical artifacts in local memory.
                  </p>
                </div>
                <span className="mt-4 text-[10px] font-mono text-zinc-500">Acquisition: 400Hz Edge ISR</span>
              </div>

              <div className="p-4 rounded-lg bg-[#111722] border border-white/[0.07] flex flex-col justify-between">
                <div>
                  <div className="w-6 h-6 rounded bg-zinc-800 border border-white/10 flex items-center justify-center mb-3">
                    <AlertTriangle className="w-3.5 h-3.5 text-zinc-300" />
                  </div>
                  <h3 className="text-xs font-semibold text-white uppercase tracking-wider mb-1.5">2. Deterministic Override</h3>
                  <p className="text-xs text-zinc-400 leading-relaxed font-normal">
                    A strictly deterministic safety rule engine inspects boundaries before AI evaluation. Desaturations beneath 92% immediately trigger Critical Level 0.
                  </p>
                </div>
                <span className="mt-4 text-[10px] font-mono text-zinc-500">Priority: Hard Safety Gate</span>
              </div>

              <div className="p-4 rounded-lg bg-[#111722] border border-white/[0.07] flex flex-col justify-between">
                <div>
                  <div className="w-6 h-6 rounded bg-zinc-800 border border-white/10 flex items-center justify-center mb-3">
                    <Radio className="w-3.5 h-3.5 text-zinc-300" />
                  </div>
                  <h3 className="text-xs font-semibold text-white uppercase tracking-wider mb-1.5">3. Sub-ms Telemetry Pipe</h3>
                  <p className="text-xs text-zinc-400 leading-relaxed font-normal">
                    Bidirectional WebSocket streams feed real-time clinical dashboards and 3D physiological projection systems with under 20 milliseconds end-to-end latency.
                  </p>
                </div>
                <span className="mt-4 text-[10px] font-mono text-zinc-500">Latency: &lt; 20ms Frame Rate</span>
              </div>

            </div>
          </section>

          {/* Minimalist Human Footer */}
          <footer className="max-w-6xl mx-auto w-full px-6 py-8 border-t border-white/[0.08] text-xs font-mono text-zinc-500 flex flex-col sm:flex-row items-center justify-between gap-4">
            <div>
              <span>&copy; 2026 HealSense Engineering. Designed for zero-failure patient care.</span>
            </div>
            <div className="flex items-center gap-4">
              <button onClick={() => setCurrentStep('private-window')} className="hover:text-zinc-300 transition-colors">
                Private Sandbox
              </button>
              <span>•</span>
              <button onClick={() => setCurrentStep('signin')} className="text-white hover:underline">
                Clinician Portal &rarr;
              </button>
            </div>
          </footer>

        </div>
      )}

      {/* ─────────────────────────────────────────────────────────────
          VIEW 3: CLINICIAN SIGN-IN / TERMINAL TRANSITION VIEW
      ────────────────────────────────────────────────────────────── */}
      {currentStep === 'signin' && (
        <main className="flex-1 max-w-md mx-auto w-full px-6 py-16 flex flex-col justify-center animate-fadeIn">

          <div className="p-6 sm:p-8 rounded-lg bg-[#101622] border border-white/[0.08] shadow-2xl">

            {/* Header */}
            <div className="flex items-center justify-between border-b border-white/[0.07] pb-4 mb-6">
              <div className="flex items-center gap-2">
                <div className="w-6 h-6 rounded bg-zinc-800 border border-white/10 flex items-center justify-center">
                  <Lock className="w-3.5 h-3.5 text-zinc-300" />
                </div>
                <span className="text-xs font-semibold uppercase tracking-wider text-white">HealSense Terminal</span>
              </div>
              <span className="text-[10px] font-mono text-zinc-500">STEP 3 / 7</span>
            </div>

            <div className="mb-6">
              <h2 className="text-lg font-medium text-white tracking-tight">Clinician Verification</h2>
              <p className="text-xs text-zinc-400 mt-1">
                Enter your institutional authorization token to unlock active patient vitals telemetry and 3D organ telemetry.
              </p>
            </div>

            <form onSubmit={handleSignInSubmit} className="space-y-4 text-xs font-mono">
              <div>
                <label className="block text-zinc-400 text-[10px] uppercase mb-1">Clinician Identity</label>
                <input
                  type="text"
                  value={clinicianId}
                  onChange={(e) => setClinicianId(e.target.value)}
                  className="w-full bg-[#0B0F15] border border-white/10 rounded px-3 py-2 text-zinc-200 focus:outline-none focus:border-zinc-400 text-xs"
                  required
                />
              </div>

              <div>
                <label className="block text-zinc-400 text-[10px] uppercase mb-1">Access Token / Hardware PIN</label>
                <input
                  type="password"
                  value={accessCode}
                  onChange={(e) => setAccessCode(e.target.value)}
                  className="w-full bg-[#0B0F15] border border-white/10 rounded px-3 py-2 text-zinc-200 focus:outline-none focus:border-zinc-400 text-xs"
                  required
                />
              </div>

              <div className="pt-2">
                <button
                  type="submit"
                  disabled={authStage === 'authorizing'}
                  className={`w-full py-2.5 rounded text-xs font-semibold transition-all flex items-center justify-center gap-2 ${
                    authStage === 'authorizing'
                      ? 'bg-zinc-800 text-zinc-400 cursor-wait'
                      : 'bg-white text-black hover:bg-zinc-200'
                  }`}
                >
                  {authStage === 'authorizing' ? (
                    <span>Validating Institutional Gateway...</span>
                  ) : authStage === 'success' ? (
                    <span className="text-emerald-700 flex items-center gap-1.5 font-bold">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Authenticated &mdash; Connecting to Telemetry...
                    </span>
                  ) : (
                    <>
                      <span>Authorize & Connect to Telemetry</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </>
                  )}
                </button>
              </div>
            </form>

            {/* Pipeline Notice */}
            <div className="mt-6 pt-4 border-t border-white/[0.06] text-[11px] font-mono text-zinc-500 space-y-2">
              <div className="flex items-center justify-between">
                <span>Next Pipeline Destination:</span>
                <span className="text-zinc-300">Telemetry Dashboard</span>
              </div>
              <div className="flex items-center justify-between">
                <span>Subsequent Stage:</span>
                <span className="text-zinc-400">3D Specimen Cockpit</span>
              </div>
            </div>

            <div className="mt-4 text-center">
              <button
                onClick={() => setCurrentStep('landing')}
                className="text-[11px] font-mono text-zinc-400 hover:text-white transition-colors"
              >
                &larr; Return to Public Landing Page
              </button>
            </div>

          </div>

        </main>
      )}

    </div>
  );
}