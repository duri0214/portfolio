document.addEventListener("DOMContentLoaded", () => {
    const mapElement = document.getElementById("commercial-area-map");
    const detailTitle = document.getElementById("commercial-area-map-detail-title");
    const detailDescription = document.getElementById(
        "commercial-area-map-detail-description",
    );
    const commercialDataElement = document.getElementById("commercial-area-map-data");
    const soilAvailabilityElement = document.getElementById(
        "soil-availability-map-data",
    );

    if (
        !mapElement ||
        !detailTitle ||
        !detailDescription ||
        !commercialDataElement ||
        !soilAvailabilityElement
    ) {
        return;
    }

    const commercialAreas = JSON.parse(commercialDataElement.textContent);
    const soilAvailabilityByPrefecture = JSON.parse(
        soilAvailabilityElement.textContent,
    );
    const commercialAreaByCode = Object.fromEntries(
        commercialAreas.map((area) => [Number(area.code), area]),
    );
    const weatherColors = {
        good: { color: "#e4f4ec", hoverColor: "#c7ead8" },
        caution: { color: "#fff6d6", hoverColor: "#fde68a" },
        bad: { color: "#fee4e2", hoverColor: "#fecaca" },
        unknown: { color: "#f1f5f9", hoverColor: "#e2e8f0" },
    };
    const soilColors = {
        ready: { color: "#bbf7d0", hoverColor: "#86efac" },
        partial: { color: "#fde68a", hoverColor: "#fcd34d" },
        pending: { color: "#fde68a", hoverColor: "#fcd34d" },
        unregistered: { color: "#fecaca", hoverColor: "#fca5a5" },
    };
    const detailUrlTemplate = mapElement.dataset.detailUrlTemplate || "";
    const soilDetailUrlTemplate = mapElement.dataset.soilDetailUrlTemplate || "";
    const modeButtons = document.querySelectorAll("[data-map-mode]");
    const soilLegend = document.getElementById("soil-map-legend");
    const weatherLegend = document.getElementById("weather-map-legend");
    let mapMode = "soil";

    const weatherPalette = (weatherCode) => {
        if (!weatherCode) return weatherColors.unknown;
        if (weatherCode.startsWith("3") || weatherCode.startsWith("4")) {
            return weatherColors.bad;
        }
        if (weatherCode.startsWith("2")) return weatherColors.caution;
        return weatherColors.good;
    };

    const setModeDescription = () => {
        const isSoilMode = mapMode === "soil";
        mapElement.setAttribute(
            "aria-label",
            isSoilMode ? "都道府県別の土壌データ利用状況" : "47都道府県の天気マップ",
        );
        detailTitle.textContent = isSoilMode
            ? "市区町村別の土壌データ利用状況"
            : "地図から都道府県を選択";
        detailDescription.textContent = isSoilMode
            ? "緑は全市区町村で閲覧可、黄は一部または集計待ち、赤は境界データ未登録です。都道府県を選ぶと土壌分析タブを開きます。"
            : "地域分析と土壌分析を確認できます。";
        if (soilLegend) soilLegend.hidden = !isSoilMode;
        if (weatherLegend) weatherLegend.hidden = isSoilMode;
        modeButtons.forEach((button) => {
            const isActive = button.dataset.mapMode === mapMode;
            button.classList.toggle("btn-primary", isActive);
            button.classList.toggle("btn-outline-primary", !isActive);
            button.setAttribute("aria-pressed", String(isActive));
        });
    };

    const renderMap = () => {
        if (!window.jpmap) return;

        const mapAreas = commercialAreas.map((area) => {
            if (mapMode === "weather") {
                const palette = weatherPalette(area.weatherCode || "");
                return {
                    code: area.code,
                    color: palette.color,
                    hoverColor: palette.hoverColor,
                };
            }

            const prefectureCode = String(Number(area.code)).padStart(2, "0");
            const availability = soilAvailabilityByPrefecture[prefectureCode];
            const palette = soilColors[availability?.status] || soilColors.unregistered;
            return {
                code: area.code,
                color: palette.color,
                hoverColor: palette.hoverColor,
            };
        });

        mapElement.replaceChildren();
        try {
            if (window.jpmapInternalMap) window.Map = window.jpmapInternalMap;
            window.jpmap.japanMap(mapElement, {
                areas: mapAreas,
                showsPrefectureName: true,
                movesIslands: true,
                width: Math.min(mapElement.clientWidth || 720, 760),
                borderLineColor: "#8795a1",
                borderLineWidth: 0.4,
                onSelect: (data) => {
                    const area = commercialAreaByCode[Number(data.code)];
                    const urlTemplate =
                        mapMode === "soil" ? soilDetailUrlTemplate : detailUrlTemplate;
                    if (!area || !urlTemplate) return;
                    window.location.assign(urlTemplate.replace("999", area.code));
                },
            });
        } finally {
            if (window.nativeMapBeforeJpmap) {
                window.Map = window.nativeMapBeforeJpmap;
            }
        }
    };

    modeButtons.forEach((button) => {
        button.addEventListener("click", () => {
            mapMode = button.dataset.mapMode;
            setModeDescription();
            renderMap();
        });
    });

    setModeDescription();
    renderMap();
});
