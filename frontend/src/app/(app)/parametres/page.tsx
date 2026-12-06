import { SettingsPanel } from "@/components/settings-panel";

export default function SettingsPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-6 p-8">
      <h1 className="text-3xl font-bold text-emsi">Paramètres</h1>
      <SettingsPanel />
    </div>
  );
}
