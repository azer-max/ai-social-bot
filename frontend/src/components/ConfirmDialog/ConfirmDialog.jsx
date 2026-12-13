import Button from "../Button/Button";
import Modal from "../Modal/Modal";

export default function ConfirmDialog({ open, title, children, confirmLabel = "Confirm", tone = "primary", loading, onConfirm, onClose }) {
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={loading}>
            Cancel
          </Button>
          <Button variant={tone} onClick={onConfirm} loading={loading}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="text-sm text-muted leading-relaxed">{children}</div>
    </Modal>
  );
}
