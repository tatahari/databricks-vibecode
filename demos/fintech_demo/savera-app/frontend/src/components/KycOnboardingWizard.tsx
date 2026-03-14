import { useState } from "react";

interface KycOnboardingWizardProps {
  onSubmit: (query: string) => void;
  accentColor: string;
}

const SAMPLE_CUSTOMER = {
  name: "Priya Sharma",
  dob: "1992-03-15",
  age: 34,
  gender: "Female",
  pan: "ABCPS1234K",
  aadhaar_last4: "4532",
  phone: "+91 98765 43210",
  email: "priya.sharma@example.com",
  occupation: "Software Engineer",
  employer: "Infosys Ltd.",
  income_band: "15-25 LPA",
  city: "Bengaluru",
  state: "Karnataka",
  risk_profile: "Moderate",
};

function KycOnboardingWizard({ onSubmit, accentColor }: KycOnboardingWizardProps) {
  const [step, setStep] = useState(0);

  const steps = ["Customer Info", "Documents", "Verify"];

  return (
    <div className="flex flex-col items-center justify-center h-full px-6 py-6">
      {/* Step indicator */}
      <div className="flex items-center gap-2 mb-6">
        {steps.map((label, i) => (
          <div key={label} className="flex items-center gap-2">
            <button
              onClick={() => setStep(i)}
              className={`flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium transition-all ${
                i === step
                  ? "text-white"
                  : i < step
                    ? "bg-savera-surface-light text-savera-text-secondary"
                    : "bg-savera-surface text-savera-text-muted"
              }`}
              style={i === step ? { backgroundColor: accentColor } : undefined}
            >
              <span className="w-5 h-5 rounded-full bg-white/20 flex items-center justify-center text-[10px] font-bold">
                {i < step ? "\u2713" : i + 1}
              </span>
              {label}
            </button>
            {i < steps.length - 1 && (
              <div className="w-8 h-px bg-savera-border" />
            )}
          </div>
        ))}
      </div>

      {/* Step content */}
      <div className="w-full max-w-2xl">
        {step === 0 && (
          <div className="glass-card p-5">
            <h3 className="text-sm font-semibold text-savera-text mb-4">
              New Customer Profile
            </h3>
            <div className="grid grid-cols-2 gap-x-6 gap-y-3">
              {Object.entries(SAMPLE_CUSTOMER).map(([key, value]) => (
                <div key={key} className="flex flex-col">
                  <label className="text-[10px] font-semibold text-savera-text-muted uppercase tracking-wider">
                    {key.replace(/_/g, " ")}
                  </label>
                  <span className="text-sm text-savera-text mt-0.5">{value}</span>
                </div>
              ))}
            </div>
            <button
              onClick={() => setStep(1)}
              className="mt-5 w-full py-2.5 rounded-lg text-sm font-medium text-white transition-all hover:opacity-90"
              style={{ backgroundColor: accentColor }}
            >
              Next: Review Documents
            </button>
          </div>
        )}

        {step === 1 && (
          <div className="glass-card p-5">
            <h3 className="text-sm font-semibold text-savera-text mb-4">
              Identity Documents
            </h3>
            <div className="grid grid-cols-2 gap-4">
              {/* PAN Card */}
              <div className="rounded-xl border border-savera-border overflow-hidden">
                <div className="bg-[#1a237e] px-4 py-3">
                  <p className="text-[10px] font-bold text-blue-200 uppercase tracking-widest">
                    Income Tax Department - Govt. of India
                  </p>
                  <p className="text-white font-bold text-lg mt-1">PAN Card</p>
                </div>
                <div className="px-4 py-3 bg-savera-surface space-y-1">
                  <div className="flex justify-between">
                    <span className="text-[10px] text-savera-text-muted">Name</span>
                    <span className="text-xs font-medium text-savera-text">PRIYA SHARMA</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[10px] text-savera-text-muted">PAN</span>
                    <span className="text-xs font-mono font-bold text-savera-text">ABCPS1234K</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[10px] text-savera-text-muted">DOB</span>
                    <span className="text-xs text-savera-text">15/03/1992</span>
                  </div>
                </div>
                <div className="px-4 py-2 bg-savera-surface-light flex items-center gap-2 border-t border-savera-border">
                  <span className="w-2 h-2 rounded-full bg-green-500" />
                  <span className="text-[10px] font-medium text-green-400">
                    Uploaded
                  </span>
                </div>
              </div>

              {/* Aadhaar Card */}
              <div className="rounded-xl border border-savera-border overflow-hidden">
                <div className="bg-gradient-to-r from-orange-600 via-white to-green-600 px-4 py-3">
                  <p className="text-[10px] font-bold text-gray-800 uppercase tracking-widest">
                    UIDAI - Government of India
                  </p>
                  <p className="text-gray-900 font-bold text-lg mt-1">Aadhaar</p>
                </div>
                <div className="px-4 py-3 bg-savera-surface space-y-1">
                  <div className="flex justify-between">
                    <span className="text-[10px] text-savera-text-muted">Name</span>
                    <span className="text-xs font-medium text-savera-text">PRIYA SHARMA</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[10px] text-savera-text-muted">Aadhaar</span>
                    <span className="text-xs font-mono font-bold text-savera-text">XXXX XXXX 4532</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[10px] text-savera-text-muted">Address</span>
                    <span className="text-xs text-savera-text text-right">Bengaluru, Karnataka</span>
                  </div>
                </div>
                <div className="px-4 py-2 bg-savera-surface-light flex items-center gap-2 border-t border-savera-border">
                  <span className="w-2 h-2 rounded-full bg-green-500" />
                  <span className="text-[10px] font-medium text-green-400">
                    Uploaded
                  </span>
                </div>
              </div>
            </div>
            <div className="flex gap-3 mt-5">
              <button
                onClick={() => setStep(0)}
                className="flex-1 py-2.5 rounded-lg text-sm font-medium text-savera-text-secondary bg-savera-surface-light border border-savera-border hover:bg-savera-surface transition-all"
              >
                Back
              </button>
              <button
                onClick={() => setStep(2)}
                className="flex-1 py-2.5 rounded-lg text-sm font-medium text-white transition-all hover:opacity-90"
                style={{ backgroundColor: accentColor }}
              >
                Next: Confirm & Verify
              </button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="glass-card p-5">
            <h3 className="text-sm font-semibold text-savera-text mb-4">
              Verification Summary
            </h3>
            <div className="space-y-3 mb-5">
              <div className="flex items-center justify-between py-2 border-b border-savera-border/30">
                <span className="text-xs text-savera-text-muted">Customer Name</span>
                <span className="text-sm font-medium text-savera-text">{SAMPLE_CUSTOMER.name}</span>
              </div>
              <div className="flex items-center justify-between py-2 border-b border-savera-border/30">
                <span className="text-xs text-savera-text-muted">PAN</span>
                <span className="text-sm font-mono text-savera-text">{SAMPLE_CUSTOMER.pan}</span>
              </div>
              <div className="flex items-center justify-between py-2 border-b border-savera-border/30">
                <span className="text-xs text-savera-text-muted">Aadhaar (last 4)</span>
                <span className="text-sm font-mono text-savera-text">{SAMPLE_CUSTOMER.aadhaar_last4}</span>
              </div>
              <div className="flex items-center justify-between py-2 border-b border-savera-border/30">
                <span className="text-xs text-savera-text-muted">Date of Birth</span>
                <span className="text-sm text-savera-text">15 Mar 1992</span>
              </div>
              <div className="flex items-center justify-between py-2 border-b border-savera-border/30">
                <span className="text-xs text-savera-text-muted">Documents</span>
                <span className="text-sm text-green-400 font-medium">2 uploaded</span>
              </div>
            </div>
            <p className="text-xs text-savera-text-muted mb-4">
              This will trigger the KYC/AML agent to run a full verification check including PAN validation (NSDL),
              Aadhaar verification (UIDAI), CKYC registry check, AML/PEP screening, and risk assessment.
            </p>
            <div className="flex gap-3">
              <button
                onClick={() => setStep(1)}
                className="flex-1 py-2.5 rounded-lg text-sm font-medium text-savera-text-secondary bg-savera-surface-light border border-savera-border hover:bg-savera-surface transition-all"
              >
                Back
              </button>
              <button
                onClick={() => {
                  const query = `Run full KYC verification for new customer: Name: ${SAMPLE_CUSTOMER.name}, PAN: ${SAMPLE_CUSTOMER.pan}, Aadhaar last 4: ${SAMPLE_CUSTOMER.aadhaar_last4}, DOB: ${SAMPLE_CUSTOMER.dob}. Verify identity documents, check CKYC registry, run AML/PEP screening, and provide risk assessment.`;
                  onSubmit(query);
                }}
                className="flex-1 py-2.5 rounded-lg text-sm font-medium text-white transition-all hover:opacity-90"
                style={{ backgroundColor: accentColor }}
              >
                Start KYC Verification
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default KycOnboardingWizard;
