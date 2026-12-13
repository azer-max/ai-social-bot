import { CheckCircle2, Copy, Save, Trash2 } from "lucide-react";
import { useState } from "react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import ConfirmDialog from "../../../../components/ConfirmDialog/ConfirmDialog";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { useAction } from "../../../../hooks/useAction";
import { aiApi } from "../../../../services/endpoints";
import { formatDateTime } from "../../../../utils/format";
import "./PromptEditor.css";

export default function PromptEditor({ prompt, onChanged }) {
  const [form, setForm] = useState({ name: prompt.name, prompt: prompt.prompt, notes: prompt.notes || "" });
  const [confirmDelete, setConfirmDelete] = useState(false);
  const dirty = form.name !== prompt.name || form.prompt !== prompt.prompt || form.notes !== (prompt.notes || "");
  const variables = [...new Set([...form.prompt.matchAll(/\{\{\s*(\w+)\s*\}\}/g)].map((m) => m[1]))];
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const [saveVersion, savingVersion] = useAction((activate) => aiApi.updatePrompt(prompt.id, { ...form, save_as_new_version: true, activate }), {
    success: (p) => `Saved as v${p.version}${p.active ? " (active)" : ""}`,
    error: "Save failed",
    onDone: (p) => onChanged(p.id),
  });
  const [saveInPlace, savingInPlace] = useAction(() => aiApi.updatePrompt(prompt.id, { ...form, save_as_new_version: false }), {
    success: "Prompt updated",
    error: "Save failed",
    onDone: (p) => onChanged(p.id),
  });
  const [activate, activating] = useAction(() => aiApi.activatePrompt(prompt.id), { success: (p) => `v${p.version} is now active`, error: "Activation failed", onDone: (p) => onChanged(p.id) });
  const [duplicate, duplicating] = useAction(() => aiApi.duplicatePrompt(prompt.id), { success: (p) => `Duplicated as v${p.version}`, error: "Duplicate failed", onDone: (p) => onChanged(p.id) });
  const [remove, removing] = useAction(() => aiApi.deletePrompt(prompt.id), { success: "Prompt deleted", error: "Delete failed", onDone: () => onChanged(null) });

  return (
    <Card
      title={
        <span className="prompt-editor-title">
          {prompt.type.replaceAll("_", " ")} <span className="mono">v{prompt.version}</span>
          {prompt.active ? <StatusBadge tone="success">Active</StatusBadge> : <StatusBadge>Inactive</StatusBadge>}
        </span>
      }
      subtitle={`Updated ${formatDateTime(prompt.updated_at)}`}
      actions={
        <div className="prompt-editor-actions">
          {!prompt.active && (
            <Button size="sm" variant="success" icon={CheckCircle2} loading={activating} onClick={activate}>
              Activate
            </Button>
          )}
          <Button size="sm" icon={Copy} loading={duplicating} onClick={duplicate}>
            Duplicate
          </Button>
          {!prompt.active && <Button size="sm" variant="ghost" icon={Trash2} onClick={() => setConfirmDelete(true)} aria-label="Delete version" />}
        </div>
      }
    >
      <div className="prompt-editor">
        <div className="prompt-editor-row">
          <div>
            <label className="label" htmlFor="prompt-name">
              Name
            </label>
            <input id="prompt-name" className="field" value={form.name} onChange={set("name")} />
          </div>
          <div>
            <label className="label" htmlFor="prompt-notes">
              Notes
            </label>
            <input id="prompt-notes" className="field" value={form.notes} onChange={set("notes")} placeholder="What changed in this version" />
          </div>
        </div>
        <div>
          <label className="label" htmlFor="prompt-text">
            Prompt
          </label>
          <textarea id="prompt-text" className="field mono prompt-editor-text" dir="auto" value={form.prompt} onChange={set("prompt")} spellCheck={false} />
        </div>
        <p className="prompt-editor-vars">
          Variables:{" "}
          {variables.length ? variables.map((v) => <code key={v}>{`{{${v}}}`}</code>) : <span>none</span>}
        </p>
        <div className="prompt-editor-footer">
          <Button variant="ghost" loading={savingInPlace} disabled={!dirty} onClick={saveInPlace}>
            Overwrite v{prompt.version}
          </Button>
          <Button icon={Save} loading={savingVersion} disabled={!dirty} onClick={() => saveVersion(false)}>
            Save as new version
          </Button>
          <Button variant="primary" icon={CheckCircle2} loading={savingVersion} disabled={!dirty} onClick={() => saveVersion(true)}>
            Save &amp; activate
          </Button>
        </div>
      </div>

      <ConfirmDialog
        open={confirmDelete}
        title={`Delete v${prompt.version}?`}
        tone="danger"
        confirmLabel="Delete"
        loading={removing}
        onClose={() => setConfirmDelete(false)}
        onConfirm={async () => {
          await remove();
          setConfirmDelete(false);
        }}
      >
        This prompt version is removed permanently. Past generations keep their recorded version number.
      </ConfirmDialog>
    </Card>
  );
}
