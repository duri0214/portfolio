(() => {
    const methodTab = document.querySelector("#ja-method-tab");
    if (!methodTab) return;

    let returnReference = null;
    let returnButton = null;

    const scrollBehavior = () =>
        window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";

    const returnToReference = () => {
        if (!returnReference?.isConnected) return;

        const reference = returnReference;
        const sourcePane = reference.closest(".tab-pane");
        const sourceTab = sourcePane
            ? document.getElementById(sourcePane.getAttribute("aria-labelledby"))
            : null;
        const focusReference = () => {
            reference.focus({ preventScroll: true });
            reference.scrollIntoView({ block: "center", behavior: scrollBehavior() });
        };

        if (sourceTab && !sourceTab.classList.contains("active")) {
            sourceTab.addEventListener("shown.bs.tab", focusReference, { once: true });
            bootstrap.Tab.getOrCreateInstance(sourceTab).show();
            return;
        }

        focusReference();
    };

    const getReturnButton = () => {
        if (returnButton) return returnButton;

        returnButton = document.createElement("button");
        returnButton.type = "button";
        returnButton.className = "ja-method-return";
        returnButton.setAttribute("aria-label", "元の場所に戻る");
        returnButton.textContent = "← 元の場所に戻る";
        returnButton.addEventListener("click", returnToReference);
        return returnButton;
    };

    document.addEventListener("click", (event) => {
        const reference = event.target.closest("[data-ja-method-ref]");
        if (!reference) return;

        const note = document.getElementById(reference.hash.slice(1));
        if (!note) return;

        event.preventDefault();
        returnReference = reference;
        note.prepend(getReturnButton());

        const focusNote = () => {
            note.focus({ preventScroll: true });
            note.scrollIntoView({ block: "center", behavior: scrollBehavior() });
        };

        if (methodTab.classList.contains("active")) {
            focusNote();
            return;
        }

        methodTab.addEventListener("shown.bs.tab", focusNote, { once: true });
        bootstrap.Tab.getOrCreateInstance(methodTab).show();
    });
})();
