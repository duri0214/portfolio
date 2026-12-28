from datetime import date
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect

from lib.geo.valueobject.coord import XarvioCoord
from soil_analysis.domain.service.municipality_soil_map import (
    MunicipalitySoilMapService,
)
from soil_analysis.domain.service.photo_processing import PhotoProcessingService
from soil_analysis.models import (
    Company,
    CompanyCategory,
    LandReviewTemplate,
    JmaArea,
    JmaPrefecture,
    JmaRegion,
    JmaCity,
    CultivationType,
    Land,
    Crop,
    LandPeriod,
    SamplingMethod,
    LandLedger,
    UserAttribute,
)
from support import exercise


def prepare_app(data, monkeypatch):
    user = data["user"]
    session = data["session"]
    category = CompanyCategory.objects.create(name="\u8fb2\u696d\u6cd5\u4eba")
    company = Company.objects.create(name="E2E", category=category)
    review_template = LandReviewTemplate.objects.create(name="E2E", comment="E2E")
    area = JmaArea.objects.create(code="01", name="E2E")
    prefecture = JmaPrefecture.objects.create(code="02", name="E2E", jma_area=area)
    region = JmaRegion.objects.create(code="03", name="E2E", jma_prefecture=prefecture)
    city = JmaCity.objects.create(code="04", name="E2E", jma_region=region)
    cultivation = CultivationType.objects.create(name="E2E")
    UserAttribute.objects.create(user=user, role=UserAttribute.Role.OWNER)
    land = Land.objects.create(
        name="E2E",
        jma_city=city,
        center="0,0",
        company=company,
        cultivation_type=cultivation,
        owner=user,
    )
    representative_land = Land.objects.create(
        name="【サンプル】山梨県代表圃場01（ぶどう）",
        jma_city=city,
        center="35.66488,138.56906",
        area=11.0,
        company=company,
        cultivation_type=cultivation,
        owner=user,
    )
    institution_category = CompanyCategory.objects.create(
        name="\u5206\u6790\u6a5f\u95a2"
    )
    institution = Company.objects.create(name="E2E", category=institution_category)
    crop = Crop.objects.create(name="E2E")
    period = LandPeriod.objects.create(name="E2E", year=2025)
    sampling = SamplingMethod.objects.create(name="E2E", times=1)
    land_ledger = LandLedger.objects.create(
        sampling_date=date(2025, 1, 1),
        analytical_agency=institution,
        crop=crop,
        land=land,
        land_period=period,
        sampling_method=sampling,
        sampling_staff=user,
    )
    monkeypatch.setattr(
        MunicipalitySoilMapService,
        "build_municipality_context",
        lambda code, similarity_level=None: {
            "municipality": SimpleNamespace(name="E2E"),
            "prefecture_id": prefecture.pk,
            "aggregation": None,
            "soil_dataset": SimpleNamespace(),
            "boundary_dataset": SimpleNamespace(),
            "boundary_source_url": "",
        },
    )
    session["chemical_import_session"] = {
        "rows": [
            {
                "row_data": {"land_name": "E2E", "row_number": 1},
                "selected_ledger_id": None,
                "status": "pending",
            }
        ],
        "total_rows": 1,
    }
    session.save()
    return {
        "company": company,
        "institution": institution,
        "land": land,
        "representative_land": representative_land,
        "city": city,
        "cultivation": cultivation,
        "land_ledger": land_ledger,
        "prefecture": prefecture,
        "review_template": review_template,
    }


def check_map_permissions(page, context, live_server, data):
    path = live_server.url + "/soil_analysis/"
    context.clear_cookies()
    page.route("https://unpkg.com/**", lambda route: route.abort())
    page.add_init_script("""
        window.jpmap = {
            japanMap: (element, options) => {
                window.__japanMapOptions = options;
                const canvas = document.createElement("canvas");
                canvas.width = 24;
                canvas.height = 24;
                window.__mapCanvas = canvas;
                element.appendChild(canvas);
                const map = Object.create(window.Map.prototype);
                map.element = canvas;
                map.render = () => {
                    const context = canvas.getContext("2d");
                    context.clearRect(0, 0, canvas.width, canvas.height);
                    Array.from({ length: 47 }, (_, index) => index + 1).forEach(
                        (code) => {
                            context.beginPath();
                            const left = code === 11 ? 1 : code === 12 ? 10 : 1;
                            const top = code === 11 || code === 12 ? 1 : 12;
                            context.moveTo(left, top);
                            context.lineTo(left + 8, top);
                            context.lineTo(left + 8, top + 8);
                            context.lineTo(left, top + 8);
                            context.closePath();
                            context.strokeStyle = options.borderLineColor;
                            context.lineWidth = options.borderLineWidth;
                            context.stroke();
                        },
                    );
                };
                canvas.addEventListener("mouseout", () => map.render());
                map.render();
            },
        };
    """)
    page.goto(path)
    expect(page.locator("#soil-availability-detail")).to_be_hidden()
    expect(page.locator("#regional-analysis-detail-actions")).to_be_hidden()
    page.evaluate("window.__japanMapOptions.onSelect({code: 11})")
    expect(page.locator("#commercial-area-map-detail-title")).to_have_text("埼玉県")
    expect(
        page.locator("#commercial-area-map-detail > #commercial-area-map-detail-title")
    ).to_have_text("埼玉県")
    expect(page.locator("#commercial-area-map-regional-summary")).to_contain_text(
        "圃場"
    )
    expect(page.locator("#soil-availability-detail")).to_be_visible()
    expect(page.locator("#soil-availability-detail")).to_have_css("display", "grid")
    regional_section = page.locator("#regional-analysis-detail-section")
    soil_section = page.locator("#soil-availability-detail")
    expect(regional_section.get_by_role("heading", name="地域分析")).to_be_visible()
    expect(soil_section.get_by_role("heading", name="土壌分析")).to_be_visible()
    expect(regional_section.locator("#regional-analysis-detail-link")).to_have_count(1)
    expect(soil_section.locator("#soil-analysis-detail-link")).to_have_count(1)
    expect(page.locator("#regional-analysis-detail-actions")).to_be_visible()
    expect(page.locator("#soil-availability-light")).to_have_class(
        "soil-traffic-signal soil-signal-unregistered"
    )
    expect(page.locator("#soil-availability-light .soil-signal-lamp")).to_have_count(3)
    expect(page.locator("#soil-availability-label")).to_have_text(
        "土壌データ: 市区町村境界データ未登録"
    )
    legend = page.locator("#soil-availability-legend")
    expect(legend).to_contain_text("凡例：")
    expect(legend).to_have_css("font-size", "12px")
    expect(legend.locator(".soil-availability-legend-item")).to_have_count(3)
    expect(legend.locator(".soil-availability-legend-item").first).to_have_css(
        "font-size", "12px"
    )
    expect(legend.locator(".soil-availability-legend-item")).to_have_text(
        ["未登録", "準備中", "利用可"]
    )
    expect(legend.locator(".soil-signal-red")).to_be_visible()
    expect(legend.locator(".soil-signal-yellow")).to_be_visible()
    expect(legend.locator(".soil-signal-green")).to_be_visible()
    expect(page.locator("#regional-analysis-detail-link")).to_have_attribute(
        "href", "/soil_analysis/prefecture/11/detail#regional-analysis"
    )
    expect(page.locator("#soil-analysis-detail-link")).to_have_attribute(
        "href", "/soil_analysis/prefecture/11/detail#soil-analysis"
    )
    expect(page.locator("#regional-analysis-detail-link")).to_have_class(
        "btn btn-sm btn-outline-primary"
    )
    expect(page.locator("#soil-analysis-detail-link")).to_have_class(
        "btn btn-sm btn-outline-primary"
    )
    page.evaluate("window.__japanMapOptions.onSelect({code: 11})")
    page.wait_for_function("""() => {
            const context = window.__mapCanvas.getContext("2d");
            const isRed = (x) => {
                const [red, green, blue] = context.getImageData(x, 5, 1, 1).data;
                return red > 200 && green < 100 && blue < 100;
            };
            return isRed(1) && !isRed(10);
        }""")
    page.evaluate("window.__japanMapOptions.onSelect({code: 12})")
    expect(page.locator("#commercial-area-map-detail-title")).to_have_text("千葉県")
    page.wait_for_function("""() => {
            const context = window.__mapCanvas.getContext("2d");
            const isRed = (x) => {
                const [red, green, blue] = context.getImageData(x, 5, 1, 1).data;
                return red > 200 && green < 100 && blue < 100;
            };
            return !isRed(1) && isRed(10);
        }""")
    assert page.url == path
    expect(page.get_by_role("button", name="地図データを管理")).to_be_disabled()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.reload()
    expect(page.get_by_role("button", name="地図データを管理")).to_be_disabled()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["admin_session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.reload()
    page.get_by_role("link", name="地図データを管理").click()
    assert "/soil_analysis/soil-map/upload" in page.url


def check_review_templates(page, context, live_server, data):
    page.goto(live_server.url + "/soil_analysis/review-templates/")
    page.get_by_role("link", name="定型コメントを追加").click()
    page.locator("#id_name").fill("画面テスト定型文")
    page.locator("#id_comment").fill("登録したコメント")
    page.get_by_role("button", name="追加する").click()
    row = page.get_by_role("row").filter(has_text="画面テスト定型文")
    expect(row).to_contain_text("登録したコメント")
    row.get_by_role("link", name="編集").click()
    page.locator("#id_comment").fill("更新したコメント")
    page.get_by_role("button", name="保存する").click()
    row = page.get_by_role("row").filter(has_text="画面テスト定型文")
    expect(row).to_contain_text("更新したコメント")
    row.get_by_role("link", name="削除").click()
    page.get_by_role("button", name="削除する").click()
    expect(page.get_by_role("row").filter(has_text="画面テスト定型文")).to_have_count(0)


def check_soil_workflows(page, context, live_server, data):
    check_map_permissions(page, context, live_server, data)
    check_review_templates(page, context, live_server, data)
    check_land_create_and_update(page, live_server, data)
    check_picture_land_association(page, live_server, data)
    check_ja_financial_method_references(page, live_server)


def check_ja_financial_method_references(page, live_server):
    """JAレポートの注記遷移、統計出典リンク、資金フローの表示を確認する。"""
    page.goto(live_server.url + "/soil_analysis/ja-financial-structure")
    expect(page.locator(".ja-finance-terms")).to_have_count(0)
    page.locator("#ja-departments-tab").click()
    expect(page.locator(".ja-waterfall-chart .ja-chart-term-badge-label")).to_have_text(
        ["銀行", "保険"]
    )
    expect(page.locator(".ja-department-table .ja-department-term-badge")).to_have_text(
        ["銀行", "保険"]
    )
    l_table = page.locator("[data-ja-department-l-table]")
    expect(l_table).to_be_visible()
    expect(l_table.locator("tbody tr")).to_have_count(8)
    financial_row = l_table.locator('[data-ja-row-key="financial"]')
    economic_row = l_table.locator('[data-ja-row-key="economic"]')
    guidance_row = l_table.locator('[data-ja-row-key="farm_guidance"]')
    total_row = l_table.locator('[data-ja-row-key="total"]')
    expect(
        financial_row.locator('[data-ja-metric-value="business_profit"]')
    ).to_have_text("2,701.5")
    expect(
        economic_row.locator('[data-ja-metric-value="business_profit"]')
    ).to_have_text("-525.9")
    expect(
        guidance_row.locator('[data-ja-metric-value="business_profit"]')
    ).to_have_text("-982.3")
    expect(total_row.locator('[data-ja-metric-value="business_profit"]')).to_have_text(
        "1,193.2"
    )
    revenue_button = page.get_by_role("button", name="事業収益", exact=True)
    revenue_button.click()
    expect(page.locator("[data-ja-selected-metric]")).to_have_text("事業収益")
    expect(revenue_button).to_have_attribute("aria-pressed", "true")
    expect(page.get_by_role("button", name="事業利益", exact=True)).to_have_attribute(
        "aria-pressed", "false"
    )
    expect(
        financial_row.locator('[data-ja-metric-value="business_revenue"]')
    ).to_be_visible()
    expect(
        financial_row.locator('[data-ja-metric-value="business_revenue"]')
    ).to_have_text("12,404.7")
    expect(total_row.locator('[data-ja-metric-value="business_revenue"]')).to_have_text(
        "40,827.4"
    )
    gross_profit_button = page.get_by_role("button", name="事業総利益", exact=True)
    gross_profit_button.click()
    expect(page.locator("[data-ja-selected-metric]")).to_have_text("事業総利益")
    expect(gross_profit_button).to_have_attribute("aria-pressed", "true")
    expect(
        financial_row.locator('[data-ja-metric-value="business_gross_profit"]')
    ).to_have_text("10,121.4")
    expect(
        guidance_row.locator('[data-ja-metric-value="business_gross_profit"]')
    ).to_have_text("-119.5")
    guidance_gross_profit = guidance_row.locator(
        '[data-ja-metric-value="business_gross_profit"]'
    )
    assert "ja-amount-negative" in guidance_gross_profit.get_attribute("class")
    page.get_by_role("button", name="事業利益", exact=True).click()
    page.set_viewport_size({"width": 360, "height": 900})
    narrow_widths = l_table.evaluate(
        "table => ({table: table.scrollWidth - table.clientWidth, panel: table.closest('[data-ja-department-l-panel]').scrollWidth - table.closest('[data-ja-department-l-panel]').clientWidth})"
    )
    assert narrow_widths == {"table": 0, "panel": 0}
    detail_table_overflows = page.locator(
        ".ja-department-table-responsive, .ja-ordinary-table-responsive"
    ).evaluate_all(
        "wrappers => wrappers.map(wrapper => wrapper.scrollWidth - wrapper.clientWidth)"
    )
    assert detail_table_overflows == [0, 0]
    assert (
        page.evaluate("document.documentElement.scrollWidth - window.innerWidth") == 0
    )
    revenue_label = page.locator(".ja-department-table tbody td").first.evaluate(
        "cell => getComputedStyle(cell, '::before').content"
    )
    assert revenue_label == '"事業収益"'

    expect(page.locator(".ja-history-chart .ja-chart-term-badge-label")).to_have_text(
        ["銀行", "保険"]
    )
    expect(page.locator(".ja-history-table .ja-department-term-badge")).to_have_text(
        ["銀行", "保険"]
    )

    references = page.locator("[data-ja-method-ref]")
    assert references.count() > 0
    for index in range(references.count()):
        reference = references.nth(index)
        href = reference.get_attribute("href")
        assert href is not None and href.startswith("#ja-method-")
        expect(page.locator(href)).to_have_count(1)
        assert (
            reference.inner_text().strip()
            == page.locator(f"{href} .ja-method-number").inner_text().strip()
        )

    ordinary_reference = page.locator(
        '[data-ja-method-ref][href="#ja-method-ordinary"]'
    ).first
    ordinary_reference.click()
    return_button = page.get_by_role("button", name="元の場所に戻る")
    expect(return_button).to_be_visible()
    return_button.click()
    expect(ordinary_reference).to_be_focused()
    expect(ordinary_reference).to_be_in_viewport()

    page.set_viewport_size({"width": 1280, "height": 900})
    page.locator("#ja-funding-tab").click()
    page.locator('[data-ja-method-ref][href="#ja-method-network"]').click()

    expect(page.locator("#ja-method")).to_be_visible()
    expect(page.locator("#ja-method-tab")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#ja-method-network")).to_be_focused()
    expect(page.locator("#ja-method-network")).to_be_in_viewport()
    expect(page.locator("#ja-method-network")).to_contain_text("JA貯金残高106兆円")
    expect(page.locator("#ja-method-network")).to_contain_text("加算しません")

    network_reference = page.locator('[data-ja-method-ref][href="#ja-method-network"]')
    expect(return_button).to_be_visible()
    return_button.click()
    expect(page.locator("#ja-funding-tab")).to_have_attribute("aria-selected", "true")
    expect(network_reference).to_be_focused()
    expect(network_reference).to_be_in_viewport()

    page.locator("#ja-method-tab").click()
    expect(page.locator("#ja-method-financial a")).to_have_text(
        ["JAバンクの仕組み", "JA共済の仕組み"]
    )
    expect(page.get_by_role("link", name="00500602")).to_have_attribute(
        "href",
        "https://www.e-stat.go.jp/stat-search/files?layout=datalist&toukei=00500602",
    )
    expect(page.get_by_role("link", name="000040431613")).to_have_attribute(
        "href",
        "https://www.e-stat.go.jp/stat-search/files?layout=datalist&stat_infid=000040431613&toukei=00500602&tstat=000001018065",
    )

    page.locator("#ja-funding-tab").click()
    expect(page.locator(".ja-network-origin-note")).to_contain_text(
        "組合員・地域利用者など"
    )
    expect(page.locator(".ja-network-origin-note")).to_contain_text(
        "JAの貯金残高 106兆円"
    )
    expect(page.locator(".ja-network-origin-explanation")).to_contain_text(
        "JAは個人ではなく農業協同組合"
    )
    network_panel = page.locator('[aria-labelledby="ja-network-flow-heading"]')
    assert network_panel.evaluate("panel => panel.scrollWidth - panel.clientWidth") == 0
    stage_calculations = page.locator(".ja-network-stage-calculation").all_inner_texts()
    assert ["".join(calculation.split()) for calculation in stage_calculations] == [
        "運用資産106兆円JA信連への預け金−57兆円農林中央金庫（直接）への預け金−13兆円＝預け金等控除後36兆円",
        "運用資産62兆円農林中央金庫への預け金−34兆円＝預け金等控除後28兆円",
        "運用資産80兆円系統内預け金の控除なし＝預け金等控除後80兆円",
    ]
    calculation_tops = page.locator(".ja-network-stage-calculation").evaluate_all(
        "calculations => calculations.map(calculation => calculation.getBoundingClientRect().top)"
    )
    assert max(calculation_tops) - min(calculation_tops) < 1
    result_rows = page.locator(".ja-network-stage-result").evaluate_all(
        "rows => rows.map(row => row.getBoundingClientRect().top)"
    )
    assert max(result_rows) - min(result_rows) < 1
    amount_alignment = page.locator(
        ".ja-network-stage-calculation-row:not(.ja-network-stage-deduction-empty)"
    ).evaluate_all(
        "rows => rows.map(row => { const label = row.querySelector('span'); const amount = row.querySelector('strong'); const rowRect = row.getBoundingClientRect(); return {labelLeft: label.getBoundingClientRect().left, rowLeft: rowRect.left, amountRight: amount.getBoundingClientRect().right, rowRight: rowRect.right}; })"
    )
    assert all(
        abs(row["labelLeft"] - row["rowLeft"]) < 1
        and abs(row["amountRight"] - row["rowRight"]) < 1
        for row in amount_alignment
    )
    recipient_note = page.locator(".ja-network-recipient-note")
    expect(recipient_note).to_contain_text("13兆円（JAから直接）")
    expect(recipient_note).to_contain_text("34兆円（JA信連から）")
    expect(recipient_note).to_contain_text("47兆円")
    expect(recipient_note).to_contain_text("資産側の総額")
    expect(recipient_note).to_contain_text("足しません")
    total_equations = page.locator(".ja-network-total-equation").all_inner_texts()
    assert ["".join(equation.split()) for equation in total_equations] == [
        "106兆円+62兆円+80兆円=248兆円",
        "36兆円+28兆円+80兆円=144兆円",
    ]
    total_row_alignment = page.locator(".ja-network-total-row").evaluate_all(
        "rows => rows.map(row => { const label = row.querySelector(':scope > strong'); const equation = row.querySelector(':scope > .ja-network-total-equation'); const rowRect = row.getBoundingClientRect(); return {labelLeft: label.getBoundingClientRect().left, rowLeft: rowRect.left, equationRight: equation.getBoundingClientRect().right, rowRight: rowRect.right}; })"
    )
    assert all(
        abs(row["labelLeft"] - row["rowLeft"]) < 1
        and abs(row["equationRight"] - row["rowRight"]) < 1
        for row in total_row_alignment
    )
    counterparty_tops = page.locator(".ja-network-stage-counterparty").evaluate_all(
        "labels => labels.map(label => label.getBoundingClientRect().top)"
    )
    assert max(counterparty_tops) - min(counterparty_tops) < 1
    expect(page.locator(".ja-network-total > p")).to_contain_text(
        "検算：運用資産 248兆円 − 系統内預け金 104兆円 ＝ 144兆円"
    )
    page.set_viewport_size({"width": 390, "height": 844})
    assert network_panel.evaluate("panel => panel.scrollWidth - panel.clientWidth") == 0
    expect(page.locator(".ja-network-stage-grid")).to_be_visible()
    expect(page.locator(".ja-network-total-equation").last).to_contain_text("144兆円")
    page.set_viewport_size({"width": 360, "height": 800})
    assert network_panel.evaluate("panel => panel.scrollWidth - panel.clientWidth") == 0
    expect(page.locator(".ja-network-recipient-note")).to_be_visible()
    expect(page.locator(".ja-network-total-equation").last).to_contain_text("144兆円")
    expect(
        page.locator(
            ".ja-network-stage-identity > span:not(.ja-network-stage-counterparty)"
        )
    ).to_have_text(["市町村段階", "都道府県段階", "全国段階"])
    expect(page.locator(".ja-network-stage-identity strong")).to_have_text(
        ["JA", "JA信連", "農林中金"]
    )
    expect(page.locator(".ja-network-stage-full-name")).to_have_text(
        [
            "農業協同組合（各JAの合算）",
            "信用農業協同組合連合会（31組織を合算）",
            "農林中央金庫",
        ]
    )
    expect(page.locator(".ja-network-stage-counterparty")).to_have_text(
        [
            "主な相手：組合員・地域利用者",
            "主な相手：JA（組織間取引が中心）",
            "主な相手：JA・信連などの会員組織",
        ]
    )
    expect(page.locator(".ja-network-stage-role")).to_have_count(3)
    expect(page.locator(".ja-network-stage-role").nth(1)).to_contain_text(
        "地域利用者への金融サービスもJAと連携"
    )
    expect(
        page.get_by_role("link", name="JA信連の役割・組織数（農林中央金庫）")
    ).to_have_attribute("href", "https://www.nochubank.or.jp/about/features/")
    expect(
        page.get_by_role("link", name="JA・信連・農林中金の役割（JAグループ）")
    ).to_have_attribute(
        "href", "https://org.ja-group.jp/pdf/jafactbook/jafactbook_2026.pdf#page=22"
    )


def check_land_create_and_update(page, live_server, data):
    """都道府県の市区町村取得完了を待ってから圃場を作成・更新する。"""
    company = data["company"]
    prefecture = data["prefecture"]
    city = data["city"]
    cultivation = data["cultivation"]
    name = "E2E UI-created field"
    page.goto(live_server.url + f"/soil_analysis/company/{company.pk}/land/create")
    page.locator("#id_name").fill(name)
    city_api_url = f"{live_server.url}/soil_analysis/prefecture/{prefecture.pk}/cities"
    with page.expect_response(city_api_url) as city_response:
        page.locator("#id_jma_prefecture").select_option(str(prefecture.pk))
    assert city_response.value.status == 200
    city_option = page.locator(f'#id_jma_city option[value="{city.pk}"]')
    expect(city_option).to_have_count(1, timeout=10000)
    expect(page.locator("#id_jma_city")).to_be_enabled()
    page.locator("#id_jma_city").select_option(str(city.pk))
    page.locator("#id_center").fill("35.5, 139.7")
    page.locator("#id_area").fill("250")
    page.locator("#id_cultivation_type").select_option(str(cultivation.pk))
    page.locator("#id_owner").select_option(str(data["user"].pk))
    page.locator("#land-create-form button[type='submit']").click()
    expect(page.locator("h1")).to_contain_text(name)
    expect(page.locator("body")).to_contain_text("35.5,139.7")

    page.locator('a[href*="/land/"][href$="/edit/"]').click()
    expect(page.locator("#id_jma_city")).to_have_value(str(city.pk))
    updated_name = "E2E UI-updated field"
    page.locator("#id_name").fill(updated_name)
    page.locator("#id_center").fill("35.6,139.8")
    page.locator("#land-create-form button[type='submit']").click()
    expect(page.locator("h1")).to_contain_text(updated_name)
    expect(page.locator("body")).to_contain_text("35.6,139.8")


def check_picture_land_association(page, live_server, data):
    """未選択時のエラー表示と、最寄り圃場とルート目的地の座標一致を確認する。"""
    photo_coordinates = [
        "34.74424,137.64905",
        "34.744,137.64921",
        "34.74374,137.64938",
        "34.7434,137.6496",
    ]
    photo_coordinate = photo_coordinates[0]
    association_land = data["association_lands"][0]
    land_coordinate = association_land.to_google().to_str()
    photo_latitude, photo_longitude = map(float, photo_coordinate.split(","))
    photo_spot = XarvioCoord(longitude=photo_longitude, latitude=photo_latitude)
    assert (
        PhotoProcessingService.calculate_distance(photo_spot, association_land) < 1000
    )

    page.goto(live_server.url + "/soil_analysis/picture/land/associate")
    expect(page.locator("#land-page-size")).to_have_value("10")
    expect(page.locator(".list-group-item")).to_have_count(10)
    for land in data["association_lands"]:
        expect(page.get_by_text(land.name, exact=False)).to_be_visible()
    with page.expect_navigation(wait_until="domcontentloaded"):
        page.locator(".pagination a.page-link").first.click()
    page_two_items = page.locator(".list-group-item")
    expect(page_two_items.first).to_be_visible()
    page_two_count = page_two_items.count()
    assert 0 < page_two_count <= 10
    page.locator('.pagination a[href*="page=1"]').click()
    expect(page.locator(".list-group-item")).to_have_count(10)
    page.locator("#land-page-size").select_option("25")
    page.locator("#land-page-size-form button[type='submit']").click()
    expect(page.locator("#land-page-size")).to_have_value("25")
    assert page.locator(".list-group-item").count() > 10

    for index, coordinate in enumerate(photo_coordinates, start=1):
        expect(
            page.get_by_role("radio", name=f"座標 {index}: {coordinate}")
        ).to_be_visible()

    submit_button = page.get_by_role("button", name="最も近い圃場を特定")
    with page.expect_response(
        lambda response: response.request.method == "POST"
        and response.url.split("?", 1)[0].endswith(
            "/soil_analysis/picture/land/associate"
        )
    ) as post_response:
        submit_button.click()
    assert post_response.value.status == 200
    expect(page.get_by_text("撮影地点を選択してください", exact=True)).to_be_visible()

    page.get_by_role("radio", name=f"座標 1: {photo_coordinate}").check()
    submit_button.click()

    expect(page.get_by_role("heading", name="写真と圃場の紐づけ結果")).to_be_visible()
    expect(page.get_by_text(association_land.name, exact=True)).to_be_visible()
    expect(page.get_by_text(f"位置: {land_coordinate}", exact=True)).to_be_visible()

    route_link = page.get_by_role("link", name="Googleマップでルートを確認する")
    expect(route_link).to_be_visible()
    route_url = route_link.get_attribute("href")
    assert route_url is not None
    assert f"/dir/{photo_coordinate}/{land_coordinate}/" in route_url


@pytest.mark.django_db(transaction=True)
def test_soil_analysis_pages(live_server, e2e_data, settings):
    """シナリオ:
    - 入力: 対象アプリの URL と圃場・利用者のテストデータ。
    - 処理: 地図管理、定型コメント、圃場登録、写真・圃場の紐づけ、JAレポートの注記・統計IDリンクを操作する。
    - 期待値: 各画面が動作し、未選択エラー、座標・ルート目的地の一致、JAレポートの注記遷移と資金フローの区別を確認する。
    """
    settings.ROKUNOHE_BASIC_AUTH_USERNAME = "e2e-user"
    settings.ROKUNOHE_BASIC_AUTH_PASSWORD = "e2e-password"
    data = e2e_data
    association_land_centers = [
        "34.7441225,137.6487867",
        "34.7438825,137.648955",
        "34.7436191,137.6491226",
        "34.7432844,137.6493423",
    ]
    data["association_lands"] = [
        Land.objects.create(
            name=f"【サンプル】静岡ススムA{index}",
            jma_city=data["city"],
            center=center,
            area=11.0,
            company=data["company"],
            cultivation_type=data["cultivation"],
            owner=data["land"].owner,
        )
        for index, center in enumerate(association_land_centers, start=1)
    ]
    for index in range(10):
        Land.objects.create(
            name=f"Pagination test field {index + 1}",
            jma_city=data["city"],
            center=f"36.{index:06d},139.{index:06d}",
            area=11.0,
            company=data["company"],
            cultivation_type=data["cultivation"],
            owner=data["land"].owner,
        )
    cases = [
        ("/soil_analysis/soil-map/municipality/01234", "page", 200, False),
        ("/soil_analysis/chemical/association/field_row/0", "page", 200, False),
        ("/soil_analysis/", "page", 200, False),
        ("/soil_analysis/reports", "page", 200, False),
        ("/soil_analysis/reports/agricultural-income", "page", 200, False),
        ("/soil_analysis/analysis-institutions/", "page", 200, False),
        ("/soil_analysis/analysis-institutions/create/", "page", 200, False),
        ("/soil_analysis/company-fields/", "page", 200, False),
        ("/soil_analysis/review-templates/", "page", 200, False),
        ("/soil_analysis/review-templates/create/", "page", 200, False),
        ("/soil_analysis/company/create", "page", 200, False),
        ("/soil_analysis/chemical/upload", "page", 200, False),
        ("/soil_analysis/hardness/upload", "page", 200, False),
        ("/soil_analysis/route_suggest/upload", "page", 200, False),
        ("/soil_analysis/farmland-risk", "page", 200, False),
        ("/soil_analysis/forest-business", "page", 200, False),
        ("/soil_analysis/ja-financial-structure", "page", 200, False),
        ("/soil_analysis/chemical/association", "page", 200, False),
        ("/soil_analysis/hardness/association", "page", 200, False),
        ("/soil_analysis/hardness/association/field_group/1", "page", 200, False),
        ("/soil_analysis/route_suggest/ordering", "page", 200, False),
        ("/soil_analysis/picture/land/associate", "page", 200, False),
        ("/soil_analysis/picture/land/associate/result", "page", 200, False),
        ("/soil_analysis/chemical/success", "page", 200, False),
        ("/soil_analysis/chemical/association/success", "page", 200, False),
        ("/soil_analysis/hardness/success", "page", 200, False),
        ("/soil_analysis/hardness/association/success", "page", 200, False),
        ("/soil_analysis/route_suggest/success", "page", 200, False),
        ("/soil_analysis/rokunohe/land-registry", "page", 401, False),
        ("/soil_analysis/rokunohe/land-registry/surveys/new", "page", 401, True),
        (
            "/soil_analysis/rokunohe/land-registry/surveys/99999999/edit",
            "page",
            401,
            True,
        ),
        (
            "/soil_analysis/rokunohe/land-registry/surveys/99999999/map.csv",
            "page",
            401,
            True,
        ),
        (
            f"/soil_analysis/analysis-institutions/{data['institution'].pk}/edit/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/analysis-institutions/{data['institution'].pk}/delete/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/company/{data['company'].pk}/land_ledger/{data['land_ledger'].pk}/standard_report",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/company/{data['company'].pk}/land_ledger/{data['land_ledger'].pk}/review/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/company/{data['company'].pk}/land/{data['land'].pk}/detail",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/company/{data['company'].pk}/land/{data['land'].pk}/edit/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/company/{data['company'].pk}/land/{data['land'].pk}/delete/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/prefecture/{data['prefecture'].pk}/detail",
            "page",
            200,
            False,
        ),
        (f"/soil_analysis/company/{data['company'].pk}/detail", "page", 200, False),
        (f"/soil_analysis/company/{data['company'].pk}/edit/", "page", 200, False),
        (f"/soil_analysis/company/{data['company'].pk}/delete/", "page", 200, False),
        (
            f"/soil_analysis/company/{data['company'].pk}/land/create",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/review-templates/{data['review_template'].pk}/edit/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/review-templates/{data['review_template'].pk}/delete/",
            "page",
            200,
            False,
        ),
        ("/soil_analysis/soil-map/upload", "page", 200, True),
        ("/soil_analysis/soil-map/municipality-boundary/upload", "page", 200, True),
    ]
    exercise(
        live_server,
        data,
        "soil_analysis",
        cases,
        extra_check=lambda page, context, server: check_soil_workflows(
            page, context, server, data
        ),
        # 非画面応答は tests/test_http_responses.py 等で確認する。
        django_routes=(
            "soil:chemical_download_sample",
            "soil:land_geocode_address",
            "soil:land_geocode_coordinate",
            "soil:hardness_generate_dummy_csv",
            "soil:hardness_delete_all",
            "soil:chemical_delete_all",
            "soil:land_ledger_create_ajax",
            "soil:prefectures",
            f"/soil_analysis/prefecture/{data['prefecture'].pk}/cities",
            "/soil_analysis/soil-map/imports/00000000-0000-0000-0000-000000000000/step",
            "soil:municipality_soil_recalculate",
        ),
    )
