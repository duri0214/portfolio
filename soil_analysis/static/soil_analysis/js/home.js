document.addEventListener("DOMContentLoaded", () => {
    const mapElement = document.getElementById("commercial-area-map");
    const detailTitle = document.getElementById("commercial-area-map-detail-title");
    const detailDescription = document.getElementById(
        "commercial-area-map-detail-description",
    );
    const regionalSummary = document.getElementById(
        "commercial-area-map-regional-summary",
    );
    const soilAvailabilityDetail = document.getElementById(
        "soil-availability-detail",
    );
    const soilAvailabilityLight = document.getElementById(
        "soil-availability-light",
    );
    const soilAvailabilityLabel = document.getElementById(
        "soil-availability-label",
    );
    const soilAnalysisDetailLink = document.getElementById(
        "soil-analysis-detail-link",
    );
    const regionalAnalysisDetailLink = document.getElementById(
        "regional-analysis-detail-link",
    );
    const regionalAnalysisDetailActions = document.getElementById(
        "regional-analysis-detail-actions",
    );
    const commercialDataElement = document.getElementById("commercial-area-map-data");
    const soilAvailabilityElement = document.getElementById(
        "soil-availability-map-data",
    );

    if (
        !mapElement ||
        !detailTitle ||
        !detailDescription ||
        !regionalSummary ||
        !soilAvailabilityDetail ||
        !soilAvailabilityLight ||
        !soilAvailabilityLabel ||
        !soilAnalysisDetailLink ||
        !regionalAnalysisDetailLink ||
        !regionalAnalysisDetailActions ||
        !commercialDataElement ||
        !soilAvailabilityElement ||
        !window.jpmap
    ) {
        return;
    }

    const commercialAreas = JSON.parse(commercialDataElement.textContent);
    const soilAvailabilityByPrefecture = JSON.parse(
        soilAvailabilityElement.textContent,
    );
    let selectedPrefectureCode = null;
    const redrawSelectedPrefecture = () => {
        const mapCanvas = mapElement.querySelector("canvas");
        if (mapCanvas) mapCanvas.dispatchEvent(new Event("mouseout"));
    };

    const installSelectedPrefectureOutline = () => {
        const mapCanvas = mapElement.querySelector("canvas");
        const context = mapCanvas?.getContext("2d");
        if (!context || !window.Path2D) return;

        const clearRect = context.clearRect.bind(context);
        const beginPath = context.beginPath.bind(context);
        const moveTo = context.moveTo.bind(context);
        const lineTo = context.lineTo.bind(context);
        const closePath = context.closePath.bind(context);
        const stroke = context.stroke.bind(context);
        let prefecturePathIndex = 0;
        let isDrawingSelectedPrefecture = false;
        let selectedPrefecturePath = null;
        let outlineFramePending = false;

        context.clearRect = (...args) => {
            prefecturePathIndex = 0;
            isDrawingSelectedPrefecture = false;
            selectedPrefecturePath = null;
            return clearRect(...args);
        };
        context.beginPath = (...args) => {
            isDrawingSelectedPrefecture =
                prefecturePathIndex < 47 &&
                prefecturePathIndex + 1 === selectedPrefectureCode;
            selectedPrefecturePath = isDrawingSelectedPrefecture
                ? new Path2D()
                : selectedPrefecturePath;
            prefecturePathIndex += 1;
            return beginPath(...args);
        };
        context.moveTo = (x, y) => {
            if (isDrawingSelectedPrefecture) selectedPrefecturePath.moveTo(x, y);
            return moveTo(x, y);
        };
        context.lineTo = (x, y) => {
            if (isDrawingSelectedPrefecture) selectedPrefecturePath.lineTo(x, y);
            return lineTo(x, y);
        };
        context.closePath = (...args) => {
            if (isDrawingSelectedPrefecture) selectedPrefecturePath.closePath();
            isDrawingSelectedPrefecture = false;
            return closePath(...args);
        };
        context.stroke = (...args) => {
            const result = stroke(...args);
            if (!selectedPrefecturePath || outlineFramePending) return result;

            // Later prefectures can redraw shared edges, so outline the captured path last.
            outlineFramePending = true;
            requestAnimationFrame(() => {
                outlineFramePending = false;
                if (!selectedPrefecturePath || selectedPrefectureCode === null) return;

                const previousStrokeStyle = context.strokeStyle;
                const previousLineWidth = context.lineWidth;
                try {
                    context.strokeStyle = "#ef4444";
                    context.lineWidth = 2;
                    stroke(selectedPrefecturePath);
                } finally {
                    context.strokeStyle = previousStrokeStyle;
                    context.lineWidth = previousLineWidth;
                }
            });
            return result;
        };
    };
    const commercialAreaByCode = Object.fromEntries(
        commercialAreas.map((area) => [Number(area.code), area]),
    );
    const weatherColors = {
        good: { color: "#e4f4ec", hoverColor: "#c7ead8" },
        caution: { color: "#fff6d6", hoverColor: "#fde68a" },
        bad: { color: "#fee4e2", hoverColor: "#fecaca" },
        unknown: { color: "#f1f5f9", hoverColor: "#e2e8f0" },
    };
    const soilStatusClasses = {
        ready: "soil-signal-ready",
        partial: "soil-signal-caution",
        pending: "soil-signal-caution",
        unregistered: "soil-signal-unregistered",
    };
    const regionalDetailUrlTemplate =
        mapElement.dataset.regionalDetailUrlTemplate || "";
    const soilDetailUrlTemplate = mapElement.dataset.soilDetailUrlTemplate || "";

    const weatherPalette = (weatherCode) => {
        if (!weatherCode) return weatherColors.unknown;
        if (weatherCode.startsWith("3") || weatherCode.startsWith("4")) {
            return weatherColors.bad;
        }
        if (weatherCode.startsWith("2")) return weatherColors.caution;
        return weatherColors.good;
    };

    const describeSoilAvailability = (prefectureCode) => {
        const availability = soilAvailabilityByPrefecture[prefectureCode];
        if (!availability) {
            return {
                className: soilStatusClasses.unregistered,
                label: "土壌データ: 市区町村境界データ未登録",
            };
        }

        const boundaryCount = Number(availability.boundary_count || 0);
        const aggregatedCount = Number(availability.aggregated_count || 0);
        const className =
            soilStatusClasses[availability.status] || soilStatusClasses.unregistered;

        if (availability.status === "ready") {
            return {
                className,
                label: `土壌データ: 利用可（${aggregatedCount}/${boundaryCount}市区町村）`,
            };
        }
        if (availability.status === "partial") {
            return {
                className,
                label: `土壌データ: 一部で利用可（${aggregatedCount}/${boundaryCount}市区町村）`,
            };
        }
        return {
            className,
            label: `土壌データ: 境界あり・集計待ち（${boundaryCount}市区町村）`,
        };
    };

    const showPrefectureDetails = (area) => {
        const prefectureCode = String(Number(area.code)).padStart(2, "0");
        const weatherName = area.weatherName || "天気未取得";
        const weatherDate = area.weatherReportingDate
            ? `（${area.weatherReportingDate}）`
            : "";
        const cropSummary = area.cropSummary || "未設定";
        const availability = describeSoilAvailability(prefectureCode);

        detailTitle.textContent = area.name;
        detailDescription.textContent = `${weatherName}${weatherDate}`;
        regionalSummary.textContent = `圃場 ${area.landCount}件・企業 ${area.companyCount}社・主な作物 ${cropSummary}`;
        soilAvailabilityLight.className =
            `soil-traffic-signal ${availability.className}`;
        soilAvailabilityLight.setAttribute("aria-label", availability.label);
        soilAvailabilityLabel.textContent = availability.label;
        soilAvailabilityDetail.hidden = false;
        regionalAnalysisDetailActions.hidden = false;
        regionalAnalysisDetailLink.href = regionalDetailUrlTemplate.replace(
            "999",
            String(area.code),
        );
        soilAnalysisDetailLink.href = soilDetailUrlTemplate.replace(
            "999",
            String(area.code),
        );
    };

    const mapAreas = commercialAreas.map((area) => {
        const palette = weatherPalette(area.weatherCode || "");
        return { code: area.code, color: palette.color, hoverColor: palette.hoverColor };
    });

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
                if (area) {
                    selectedPrefectureCode = Number(data.code);
                    showPrefectureDetails(area);
                    redrawSelectedPrefecture();
                }
            },
        });
        // japan-map-js 1.0.1 paints one prefecture path per code, in ascending order.
        installSelectedPrefectureOutline();
    } finally {
        if (window.nativeMapBeforeJpmap) window.Map = window.nativeMapBeforeJpmap;
    }
});
