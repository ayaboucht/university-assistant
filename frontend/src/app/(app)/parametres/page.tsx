import { SettingsPanel } from "@/components/settings-panel";

export default function SettingsPage() {
  return (
    <div className="mx-auto max-w-3xl p-8">
      <h1 className="text-3xl font-bold text-emsi">Paramètres</h1>
      <p className="mt-2 mb-8 text-muted">
        Personnalise ton expérience. Les changements sont enregistrés
        automatiquement sur cet appareil.
      </p>
      <SettingsPanel />
    </div>
  );
}
