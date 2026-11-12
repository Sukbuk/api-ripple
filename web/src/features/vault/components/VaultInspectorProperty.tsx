import type { ReactNode } from "react";

type VaultInspectorPropertyProps = {
  label: string;
  value: ReactNode;
  /** Use monospace wrapping for paths and ids. */
  mono?: boolean;
};

export default function VaultInspectorProperty({ label, value, mono = false }: VaultInspectorPropertyProps) {
  const valueClass = mono
    ? "vault-inspector-field__value vault-inspector-field__value--mono"
    : "vault-inspector-field__value";

  return (
    <div className="vault-inspector-field">
      <div className="vault-inspector-field__label">{label}</div>
      <div className={valueClass}>{value}</div>
    </div>
  );
}

