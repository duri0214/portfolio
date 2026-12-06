(() => {
    const inputModeRadios = document.querySelectorAll('[name="utm_input_mode"]');
    const sampleModePanel = document.getElementById("utm-sample-mode-panel");
    const manualModePanel = document.getElementById("utm-manual-mode-panel");
    const gridZoneInput = document.getElementById("id_grid_zone_designator");
    const eastingInput = document.getElementById("id_easting");
    const northingInput = document.getElementById("id_northing");

    const updateInputMode = () => {
        const selectedMode = document.querySelector('[name="utm_input_mode"]:checked');
        const mode = selectedMode ? selectedMode.value : "sample";
        sampleModePanel.hidden = mode !== "sample";
        manualModePanel.hidden = mode !== "manual";
    };

    inputModeRadios.forEach((radio) => {
        radio.addEventListener("change", updateInputMode);
    });
    updateInputMode();

    const startButton = document.getElementById("utm-speech-start");
    const status = document.getElementById("utm-speech-status");
    const statusMessage = document.getElementById("utm-speech-status-message");
    const speechIndicator = document.getElementById("utm-speech-indicator");
    const transcriptOutput = document.getElementById("utm-speech-transcript");
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!startButton || !status || !statusMessage) {
        return;
    }

    const setStatus = (message, isListening = false) => {
        statusMessage.textContent = message;
        if (speechIndicator) {
            speechIndicator.hidden = !isListening;
        }
        status.classList.toggle("text-primary", isListening);
    };

    if (!SpeechRecognition) {
        startButton.disabled = true;
        setStatus("このブラウザは音声認識に対応していません。座標を手入力してください。");
        return;
    }

    const letterPronunciations = {
        "シー": "C",
        "ディー": "D",
        "イー": "E",
        "エフ": "F",
        "ジー": "G",
        "エイチ": "H",
        "ジェイ": "J",
        "ケイ": "K",
        "エル": "L",
        "エム": "M",
        "エヌ": "N",
        "ピー": "P",
        "キュー": "Q",
        "アール": "R",
        "エス": "S",
        "ティー": "T",
        "ユー": "U",
        "ブイ": "V",
        "ダブリュー": "W",
        "エックス": "X",
    };
    const digitPronunciations = {
        "ゼロ": "0",
        "レイ": "0",
        "マル": "0",
        "イチ": "1",
        "ニ": "2",
        "サン": "3",
        "ヨン": "4",
        "シチ": "7",
        "ゴ": "5",
        "ロク": "6",
        "ナナ": "7",
        "ハチ": "8",
        "キュウ": "9",
        "ク": "9",
        "シ": "4",
        "零": "0",
        "〇": "0",
        "一": "1",
        "二": "2",
        "三": "3",
        "四": "4",
        "五": "5",
        "六": "6",
        "七": "7",
        "八": "8",
        "九": "9",
    };

    const replacePronunciations = (value, pronunciations) => {
        const words = Object.keys(pronunciations).sort(
            (first, second) => second.length - first.length
        );
        const pattern = new RegExp(words.join("|"), "g");
        return value.replace(pattern, (word) => pronunciations[word]);
    };

    const parseSpokenCoordinate = (transcript) => {
        let normalized = transcript.normalize("NFKC").toUpperCase();
        normalized = normalized.replace(/[\u3041-\u3096]/g, (character) =>
            String.fromCharCode(character.charCodeAt(0) + 0x60)
        );
        normalized = replacePronunciations(normalized, letterPronunciations);
        normalized = replacePronunciations(normalized, digitPronunciations);
        normalized = normalized.replace(/[\s、,，。・:：;；/／\-‐‑]/g, "");

        const eastingMatch = normalized.match(/E(?:ASTING)?([0-9]{5,7})/);
        const northingMatch = normalized.match(/N(?:ORTHING)?([0-9]{6,8})/);
        const gridZonePrefix = eastingMatch
            ? normalized.slice(0, eastingMatch.index)
            : "";
        const gridZoneMatch = gridZonePrefix.match(/([0-9]{1,2})([C-HJ-NP-X])/);
        if (!gridZoneMatch || !eastingMatch || !northingMatch) {
            return null;
        }

        return {
            gridZone: `${gridZoneMatch[1]}${gridZoneMatch[2]}`,
            easting: eastingMatch[1],
            northing: northingMatch[1],
        };
    };

    startButton.addEventListener("click", () => {
        let recognition;
        try {
            recognition = new SpeechRecognition();
        } catch {
            setStatus("音声入力を開始できませんでした。座標を手入力してください。");
            return;
        }

        recognition.lang = "ja-JP";
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;
        let resultReceived = false;
        let recognitionFailed = false;

        startButton.disabled = true;
        setStatus("マイクを起動しています…", true);
        if (transcriptOutput) {
            transcriptOutput.textContent = "";
        }

        recognition.addEventListener("start", () => {
            setStatus("マイクで聞き取り中です。ゾーン、E、Nの順に読み上げてください。", true);
        });

        recognition.addEventListener("result", (event) => {
            resultReceived = true;
            const transcript = event.results[0][0].transcript;
            const coordinate = parseSpokenCoordinate(transcript);
            if (transcriptOutput) {
                transcriptOutput.textContent = `認識した内容: ${transcript}`;
            }

            if (!coordinate) {
                setStatus("読み上げた内容をUTM座標として認識できませんでした。画面の例に沿って読み上げるか、手入力してください。");
                return;
            }

            gridZoneInput.value = coordinate.gridZone;
            eastingInput.value = coordinate.easting;
            northingInput.value = coordinate.northing;
            setStatus("認識した座標を下のグリッドゾーン指定・E・N欄に反映しました。値を確認してから変換してください。");
        });

        recognition.addEventListener("error", (event) => {
            recognitionFailed = true;
            if (event.error === "not-allowed" || event.error === "service-not-allowed") {
                setStatus("マイクの利用が許可されませんでした。手入力してください。");
            } else {
                setStatus("音声を認識できませんでした。もう一度試すか、手入力してください。");
            }
        });

        recognition.addEventListener("end", () => {
            startButton.disabled = false;
            if (!resultReceived && !recognitionFailed) {
                setStatus("音声を認識できませんでした。もう一度試すか、座標を手入力してください。");
            }
        });

        try {
            recognition.start();
        } catch {
            startButton.disabled = false;
            setStatus("音声入力を開始できませんでした。座標を手入力してください。");
        }
    });
})();
