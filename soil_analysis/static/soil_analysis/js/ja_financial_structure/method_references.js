(() => {
    const methodTab = document.querySelector("#ja-method-tab");
    if (!methodTab) return;

    document.addEventListener("click", (event) => {
        const reference = event.target.closest("[data-ja-method-ref]");
        if (!reference) return;

        const note = document.getElementById(reference.hash.slice(1));
        if (!note) return;

        event.preventDefault();
        const focusNote = () => {
            note.focus({ preventScroll: true });
            const behavior = window.matchMedia("(prefers-reduced-motion: reduce)").matches
                ? "auto"
                : "smooth";
            note.scrollIntoView({ block: "center", behavior });
        };

        if (methodTab.classList.contains("active")) {
            focusNote();
            return;
        }

        methodTab.addEventListener("shown.bs.tab", focusNote, { once: true });
        bootstrap.Tab.getOrCreateInstance(methodTab).show();
    });
})();
