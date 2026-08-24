import { stepUpMfa } from "./api.js";

let stepUpPromise = null;

export function promptStepUp() {
  if (stepUpPromise) return stepUpPromise;
  stepUpPromise = new Promise((resolve, reject) => {
    const overlay = document.getElementById("stepUpOverlay");
    const form = document.getElementById("stepUpForm");
    const input = document.getElementById("stepUpCode");
    const errorNode = document.getElementById("stepUpError");
    const submitBtn = document.getElementById("stepUpSubmit");
    const cancelBtn = document.getElementById("stepUpCancel");
    if (!overlay || !form || !input) {
      stepUpPromise = null;
      reject(new Error("Step-up UI unavailable"));
      return;
    }
    overlay.classList.remove("hidden");
    input.value = "";
    if (errorNode) {
      errorNode.textContent = "";
      errorNode.classList.add("hidden");
    }
    input.focus();

    const finish = (fn) => {
      form.onsubmit = null;
      if (cancelBtn) cancelBtn.onclick = null;
      overlay.classList.add("hidden");
      stepUpPromise = null;
      fn();
    };

    form.onsubmit = async (event) => {
      event.preventDefault();
      event.stopImmediatePropagation();
      if (submitBtn) submitBtn.disabled = true;
      try {
        await stepUpMfa(String(input.value || "").trim());
        finish(() => resolve(true));
      } catch (error) {
        if (errorNode) {
          errorNode.textContent = error.message || "Verification failed";
          errorNode.classList.remove("hidden");
        }
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    };
    if (cancelBtn) {
      cancelBtn.onclick = () => finish(() => reject(new Error("Step-up cancelled")));
    }
  });
  return stepUpPromise;
}
