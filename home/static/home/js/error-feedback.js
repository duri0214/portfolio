(() => {
    const shakeClass = "portfolio-error-feedback-shake";
    const animationName = "portfolio-error-feedback-shake";

    window.portfolioErrorFeedback = {
        shakeButton(button) {
            if (!(button instanceof HTMLElement)) {
                return;
            }

            if (
                window.matchMedia("(prefers-reduced-motion: reduce)").matches ||
                button.classList.contains(shakeClass)
            ) {
                return;
            }

            const removeShake = (event) => {
                if (event.target !== button || event.animationName !== animationName) {
                    return;
                }

                button.classList.remove(shakeClass);
                button.removeEventListener("animationend", removeShake);
                button.removeEventListener("animationcancel", removeShake);
            };

            button.addEventListener("animationend", removeShake);
            button.addEventListener("animationcancel", removeShake);
            button.classList.add(shakeClass);
        },
    };
})();
