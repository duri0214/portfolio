(() => {
    const radios = document.querySelectorAll('[name="utm_sample"]');
    const gridZoneInput = document.getElementById("id_grid_zone_designator");
    const eastingInput = document.getElementById("id_easting");
    const northingInput = document.getElementById("id_northing");

    radios.forEach((radio) => {
        radio.addEventListener("change", () => {
            gridZoneInput.value = radio.dataset.gridZone;
            eastingInput.value = radio.dataset.easting;
            northingInput.value = radio.dataset.northing;
        });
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

    startButton.addEventListener("click", () => {
        const recognition = new SpeechRecognition();
        recognition.lang = "ja-JP";
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        recognition.addEventListener("start", () => {
            status.textContent = "聞き取り中です。グリッドゾーン指定、東距、北距を読み上げてください。";
            transcriptOutput.textContent = "";
        });

        recognition.addEventListener("result", (event) => {
            const transcript = event.results[0][0].transcript;
            let normalizedTranscript = transcript.normalize("NFKC").toUpperCase();
            const bandPronunciations = {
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
            Object.entries(bandPronunciations).forEach(([pronunciation, letter]) => {
                normalizedTranscript = normalizedTranscript.replace(
                    new RegExp(`(\\d{1,2})\\s*${pronunciation}`, "g"),
                    `$1${letter}`
                );
            });
            const numbers = normalizedTranscript.match(/\d+(?:\.\d+)?/g) || [];
            const gridZoneMatch = normalizedTranscript.match(
                /(?:^|[^\d])(\d{1,2})\s*([C-HJ-NP-X])(?=$|[^A-Z])/u
            );
            transcriptOutput.textContent = `認識した内容: ${transcript}`;

            if (numbers.length !== 3 || !gridZoneMatch) {
                status.textContent = "グリッドゾーン指定・東距・北距を読み取れませんでした。入力欄を確認して手入力してください。";
                return;
            }

            gridZoneInput.value = `${gridZoneMatch[1]}${gridZoneMatch[2]}`;
            eastingInput.value = numbers[1];
            northingInput.value = numbers[2];
            radios.forEach((radio) => {
                radio.checked = false;
            });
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
