import { useState, useEffect } from 'react';
import { Loader2, Mail, Send, CheckCircle, XCircle } from 'lucide-react';
import {
  getNotificationConfig,
  saveNotificationConfig,
  sendTestEmail,
  sendAlertReport,
} from '../api';
import { Card } from '../components/Card';

const inputClass =
  'w-full bg-[var(--bg-primary)] border border-[var(--border)] rounded-[var(--radius-md)] px-3 py-2 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--accent)] focus:shadow-[var(--shadow-glow-accent)] transition-shadow placeholder:text-[var(--text-secondary)]';

const btnBase =
  'px-4 py-2 text-sm font-medium rounded-[var(--radius-md)] transition-all disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2';

function StatusMessage({ message, type }: { message: string; type: 'success' | 'error' }) {
  const Icon = type === 'success' ? CheckCircle : XCircle;
  const color = type === 'success' ? 'text-green-400' : 'text-red-400';
  return (
    <div className={`flex items-center gap-2 text-sm ${color} animate-fade-in-up`}>
      <Icon className="w-4 h-4" />
      {message}
    </div>
  );
}

export default function Settings() {
  const [config, setConfig] = useState({
    smtp_host: '',
    smtp_port: 587,
    smtp_username: '',
    smtp_password: '',
    from_address: '',
    recipients: '',
    enabled: false,
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [sending, setSending] = useState(false);
  const [feedback, setFeedback] = useState<{ message: string; type: 'success' | 'error' } | null>(null);

  useEffect(() => {
    getNotificationConfig()
      .then((data) => {
        setConfig({
          smtp_host: data.smtp_host || '',
          smtp_port: data.smtp_port || 587,
          smtp_username: data.smtp_username || '',
          smtp_password: data.smtp_password || '',
          from_address: data.from_address || '',
          recipients: (data.recipients || []).join(', '),
          enabled: data.enabled || false,
        });
      })
      .catch(() => {
        // Config endpoint may not exist yet, use defaults
      })
      .finally(() => setLoading(false));
  }, []);

  const showFeedback = (message: string, type: 'success' | 'error') => {
    setFeedback({ message, type });
    setTimeout(() => setFeedback(null), 5000);
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await saveNotificationConfig({
        smtp_host: config.smtp_host,
        smtp_port: config.smtp_port,
        smtp_username: config.smtp_username,
        smtp_password: config.smtp_password,
        from_address: config.from_address,
        recipients: config.recipients.split(',').map((r) => r.trim()).filter(Boolean),
        enabled: config.enabled,
      });
      showFeedback('Configuration saved successfully', 'success');
    } catch (e) {
      showFeedback(`Failed to save: ${e}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    try {
      const result = await sendTestEmail();
      if (result.status === 'ok') {
        showFeedback('Test email sent successfully', 'success');
      } else {
        showFeedback(`Test failed: ${(result as { message?: string }).message || 'Unknown error'}`, 'error');
      }
    } catch (e) {
      showFeedback(`Test failed: ${e}`, 'error');
    } finally {
      setTesting(false);
    }
  };

  const handleSendReport = async () => {
    setSending(true);
    try {
      const result = await sendAlertReport(7);
      if (result.status === 'ok') {
        showFeedback(`Alert report sent to ${result.recipients} recipient(s)`, 'success');
      } else {
        showFeedback(`Send failed: ${(result as { message?: string }).message || 'Unknown error'}`, 'error');
      }
    } catch (e) {
      showFeedback(`Send failed: ${e}`, 'error');
    } finally {
      setSending(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-8 h-8 animate-spin text-[var(--accent)]" />
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-2xl">
      <h1 className="text-xl font-semibold">Notification Settings</h1>

      <Card className="p-6 space-y-5">
        <h3 className="text-sm font-medium flex items-center gap-2">
          <Mail className="w-4 h-4 text-[var(--accent)]" />
          SMTP Configuration
        </h3>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="text-xs text-[var(--text-secondary)] mb-1 block">SMTP Host</label>
            <input
              type="text"
              placeholder="smtp.gmail.com"
              value={config.smtp_host}
              onChange={(e) => setConfig({ ...config, smtp_host: e.target.value })}
              className={inputClass}
            />
          </div>
          <div>
            <label className="text-xs text-[var(--text-secondary)] mb-1 block">SMTP Port</label>
            <input
              type="number"
              value={config.smtp_port}
              onChange={(e) => setConfig({ ...config, smtp_port: Number(e.target.value) })}
              className={inputClass}
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="text-xs text-[var(--text-secondary)] mb-1 block">Username</label>
            <input
              type="text"
              placeholder="user@example.com"
              value={config.smtp_username}
              onChange={(e) => setConfig({ ...config, smtp_username: e.target.value })}
              className={inputClass}
            />
          </div>
          <div>
            <label className="text-xs text-[var(--text-secondary)] mb-1 block">Password</label>
            <input
              type="password"
              placeholder="App password"
              value={config.smtp_password}
              onChange={(e) => setConfig({ ...config, smtp_password: e.target.value })}
              className={inputClass}
            />
          </div>
        </div>

        <div>
          <label className="text-xs text-[var(--text-secondary)] mb-1 block">From Address</label>
          <input
            type="email"
            placeholder="alerts@yourcompany.com"
            value={config.from_address}
            onChange={(e) => setConfig({ ...config, from_address: e.target.value })}
            className={inputClass}
          />
        </div>

        <div>
          <label className="text-xs text-[var(--text-secondary)] mb-1 block">
            Recipients (comma-separated)
          </label>
          <input
            type="text"
            placeholder="team@company.com, oncall@company.com"
            value={config.recipients}
            onChange={(e) => setConfig({ ...config, recipients: e.target.value })}
            className={inputClass}
          />
        </div>

        <div className="flex items-center gap-2">
          <input
            type="checkbox"
            id="enabled"
            checked={config.enabled}
            onChange={(e) => setConfig({ ...config, enabled: e.target.checked })}
            className="accent-[var(--accent)]"
          />
          <label htmlFor="enabled" className="text-sm text-[var(--text-secondary)]">
            Enable email notifications
          </label>
        </div>

        {feedback && <StatusMessage message={feedback.message} type={feedback.type} />}

        <div className="flex gap-3 pt-2">
          <button
            onClick={handleSave}
            disabled={saving}
            className={`${btnBase} bg-[var(--accent)] text-white hover:opacity-90`}
          >
            {saving && <Loader2 className="w-4 h-4 animate-spin" />}
            Save Configuration
          </button>
          <button
            onClick={handleTest}
            disabled={testing || !config.smtp_host}
            className={`${btnBase} bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border)] hover:border-[var(--accent)]`}
          >
            {testing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Mail className="w-4 h-4" />}
            Send Test Email
          </button>
          <button
            onClick={handleSendReport}
            disabled={sending || !config.smtp_host}
            className={`${btnBase} bg-[var(--bg-hover)] text-[var(--text-primary)] border border-[var(--border)] hover:border-[var(--accent)]`}
          >
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            Send Report Now
          </button>
        </div>
      </Card>
    </div>
  );
}
