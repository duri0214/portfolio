(() => {
    const sampleRadios = document.querySelectorAll('[name="utm_sample"]');
    const gridZoneInput = document.getElementById("id_grid_zone_designator");
    const eastingInput = document.getElementById("id_easting");
    const northingInput = document.getElementById("id_northing");

    const clearSampleSelection = () => {
        sampleRadios.forEach((radio) => {
            radio.checked = false;
        });
    };

    const applySample = (radio) => {
        gridZoneInput.value = radio.dataset.gridZone;
        eastingInput.value = radio.dataset.easting;
        northingInput.value = radio.dataset.northing;
    };

    sampleRadios.forEach((radio) => {
        radio.addEventListener("change", () => applySample(radio));
    });

    const selectedSample = document.querySelector('[name="utm_sample"]:checked');
    if (selectedSample && gridZoneInput && eastingInput && northingInput) {
        applySample(selectedSample);
    }

    [gridZoneInput, eastingInput, northingInput].forEach((input) => {
        if (input) {
            input.addEventListener("input", clearSampleSelection);
        }
    });

    const startButton = document.getElementById("utm-speech-start");
    const status = document.getElementById("utm-speech-status");
    const transcriptOutput = document.getElementById("utm-speech-transcript");
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!startButton || !status) {
        return;
    }

    if (!SpeechRecognition) {
        startButton.disabled = true;
        status.textContent = "このブラウザは音声認識に対応していません。座標を手入力してください。";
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
        const recognition = new SpeechRecognition();
        recognition.lang = "ja-JP";
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        recognition.addEventListener("start", () => {
            status.textContent = "ゾーン、E、Nの順に、英字名と数字を一字ずつ読み上げてください。";
            transcriptOutput.textContent = "";
        });

        recognition.addEventListener("result", (event) => {
            const transcript = event.results[0][0].transcript;
            const coordinate = parseSpokenCoordinate(transcript);
            transcriptOutput.textContent = `認識した内容: ${transcript}`;

            if (!coordinate) {
                status.textContent = "ゾーン、E、Nを読み取れませんでした。画面の例に沿って読み上げるか、手入力してください。";
                return;
            }

            gridZoneInput.value = coordinate.gridZone;
            eastingInput.value = coordinate.easting;
            northingInput.value = coordinate.northing;
            clearSampleSelection();
            status.textContent = "座標を入力欄に反映しました。値を確認・修正してから変換してください。";
        });

        recognition.addEventListener("error", (event) => {
            if (event.error === "not-allowed" || event.error === "service-not-allowed") {
                status.textContent = "マイクの利用が許可されませんでした。手入力をご利用ください。";
            } else {
                status.textContent = "音声を認識できませんでした。もう一度試すか、手入力してください。";
            }
        });

        recognition.addEventListener("end", () => {
            if (status.textContent.startsWith("聞き取り中")) {
                status.textContent = "音声認識が終了しました。必要ならもう一度お試しください。";
            }
        });

        try {
            recognition.start();
        } catch {
            status.textContent = "音声入力を開始できませんでした。座標を手入力してください。";
        }
    });
})();
