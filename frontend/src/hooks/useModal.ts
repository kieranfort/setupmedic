import { type RefObject, useEffect } from "react";

/** Opens a dialog, and returns focus to where it was when the dialog goes away. */
export function useModal(ref: RefObject<HTMLDialogElement | null>) {
  useEffect(() => {
    const dialog = ref.current;
    const opener = document.activeElement;
    dialog?.showModal();
    return () => {
      dialog?.close();
      // React has already removed the dialog, so the browser can't do this itself.
      if (document.activeElement === document.body && opener instanceof HTMLElement) opener.focus();
    };
  }, [ref]);
}
