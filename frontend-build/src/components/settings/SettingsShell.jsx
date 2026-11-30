import { Info } from 'lucide-react';

/** Consistent header + optional status note wrapper for settings sections. */
export default function SettingsShell({ title, description, note, comingSoon = false, children }) {
  return (
    <div className="settings-section">
      <header className="section-head">
        <h1 style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          {title}
          {comingSoon && <span className="badge badge-amber">Coming soon</span>}
        </h1>
        {description && <p>{description}</p>}
      </header>
      {children}
      {note && <p className="muted-note settings-note"><Info size={13} /> {note}</p>}
    </div>
  );
}
