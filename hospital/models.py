from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class WardType(models.Model):
    name = models.CharField(verbose_name="病棟種", max_length=100, unique=True)

    def __str__(self):
        return self.name


class Ward(models.Model):
    abbreviation = models.CharField(verbose_name="略称", unique=True, max_length=10)
    ward_type = models.ForeignKey(
        WardType, verbose_name="病棟種", on_delete=models.CASCADE
    )
    name = models.CharField(
        verbose_name="病棟名", max_length=100, null=False, blank=False
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return self.name


class City(models.Model):
    name = models.CharField(verbose_name="エリア", max_length=100, unique=True)

    def __str__(self):
        return self.name


class CitySector(models.Model):
    name = models.CharField(verbose_name="市区", max_length=100)
    city = models.ForeignKey(City, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return self.name


class Election(models.Model):
    name = models.CharField(verbose_name="選挙名", max_length=255, unique=True)
    execution_date = models.DateField(verbose_name="執行日")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return self.name


class VotePlace(models.Model):
    name = models.CharField(max_length=255)

    def __str__(self):
        return self.name


class UserAttribute(models.Model):
    """
    病院アプリケーション特有の属性。

    - Django 標準の auth.User と 1:1 で紐づく（認証や氏名・メール等は auth.User を参照）
    - 病院ドメイン固有の情報を保持

    Attributes:
        - user (OneToOneField): ユーザ
        - role (CharField): ロール (STAFF/PATIENT)
        - address (TextField): 住所
        - date_of_birth (DateField | None): 生年月日。病院スタッフには不要
        - remark (TextField): 備考
        - experience_years (PositiveSmallIntegerField): 看護師経験年数
        - can_supervise_new_staff (BooleanField): 新人の指導可否
        - requires_supervision (BooleanField): 勤務時の指導者要否
        - contract_work_ratio (PositiveSmallIntegerField): 契約稼働率
        - max_consecutive_workdays (PositiveSmallIntegerField): 連続勤務上限
        - created_at (DateTimeField): 作成日時
        - updated_at (DateTimeField): 更新日時
    """

    class Role(models.TextChoices):
        """
        Note: 定義は (クラス属性名, DB保存値, 表示ラベル) の順。
              コード内では UserAttribute.Role.STAFF のように英語定数を使用。
              DB には "staff" が保存され、表示には get_role_display() で「病院スタッフ」が返される。
        """

        STAFF = "staff", "病院スタッフ"
        PATIENT = "patient", "患者"

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="userAttribute",
        verbose_name="ユーザ",
    )
    role = models.CharField(
        max_length=20,
        choices=Role,
        verbose_name="ロール",
    )
    address = models.TextField(verbose_name="住所")
    date_of_birth = models.DateField(verbose_name="生年月日", null=True)
    remark = models.TextField(verbose_name="備考", null=True, blank=True)
    experience_years = models.PositiveSmallIntegerField(
        verbose_name="看護師経験年数",
        default=0,
        help_text="勤務表で経験者数を指定するときに使用します。資格や指導能力は別項目で管理します。",
    )
    can_supervise_new_staff = models.BooleanField(
        verbose_name="新人の指導が可能",
        default=False,
    )
    requires_supervision = models.BooleanField(
        verbose_name="勤務時に指導者が必要",
        default=False,
    )
    contract_work_ratio = models.PositiveSmallIntegerField(
        verbose_name="契約稼働率 (%)",
        default=100,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="勤務可能量の比率です。勤務実績の稼働率ではありません。",
    )
    max_consecutive_workdays = models.PositiveSmallIntegerField(
        verbose_name="連続勤務上限（日）",
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(31)],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return self.user.get_full_name() or self.user.username


class NurseWorkday(models.Model):
    """
    看護師1人分の勤務予定日。

    Attributes:
        nurse: 勤務する看護師（病院スタッフ）
        work_date: 勤務予定日
    """

    nurse = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="nurse_workdays",
        verbose_name="看護師",
    )
    work_date = models.DateField(verbose_name="勤務予定日")

    class Meta:
        ordering = ["work_date", "nurse__username"]
        constraints = [
            models.UniqueConstraint(
                fields=["nurse", "work_date"], name="unique_nurse_workday"
            )
        ]

    def __str__(self):
        return f"{self.nurse} - {self.work_date:%Y-%m-%d}"


class NurseWorkdayPreference(models.Model):
    class Preference(models.TextChoices):
        DAY_OFF = "off", "休み希望"
        WORK = "work", "勤務希望"

    nurse = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="nurse_workday_preferences",
        verbose_name="看護師",
    )
    work_date = models.DateField(verbose_name="希望日")
    preference = models.CharField(
        max_length=4,
        choices=Preference,
        verbose_name="勤務希望",
    )

    class Meta:
        ordering = ["work_date", "nurse__username"]
        constraints = [
            models.UniqueConstraint(
                fields=["nurse", "work_date"], name="unique_nurse_workday_preference"
            )
        ]

    def __str__(self):
        return f"{self.nurse} - {self.work_date:%Y-%m-%d} ({self.get_preference_display()})"


class ElectionLedger(models.Model):
    """
    選挙事務用の請求者名簿と事務処理簿の入力項目をまとめた、事務処理台帳

    Note: モデルフィールドで choices 属性が設定されている場合、get_FOO_display() メソッドが自動生成される。
            これにより、レコード内部値に代替する表示名（"代理・直接" など）を取得することができます。
    >>> ledger = ElectionLedger.objects.get(id=1)
    >>> print(ledger.get_billing_method_display())

    Attributes:
        - election (ForeignKey): 選挙名
        - voter (ForeignKey): 投票者氏名
        - vote_ward (ForeignKey): 病棟名
        - vote_city_sector (ForeignKey): 投票区名
        - remark (CharField): 備考
        - billing_method (IntegerField): 投票用紙の請求方法
        - proxy_billing_request_date (DateField): 代理請求依頼日
        - proxy_billing_date (DateField): 代理請求日
        - ballot_received_date (DateField): 投票用紙受領日
        - vote_date (DateField): 投票日（投票済みか否かを判断できる）
        - vote_place (ForeignKey): 投票場所
        - vote_observer (ForeignKey): 投票立会人
        - applied_for_proxy_voting (BooleanField): 代理投票申請の有無
        - delivery_date (DateField): 投票用紙送付日
        - created_at (DateTimeField): 取込日時
        - updated_at (DateTimeField): 更新日時
    """

    class BillingMethod(models.IntegerChoices):
        """
        Note: 定義は (クラス属性名, DB保存値, 表示ラベル) の順。
              コード内では ElectionLedger.BillingMethod.PROXY_DIRECT のように英語定数を使用。
              DB には整数値が保存され、表示には get_billing_method_display() で日本語ラベルが返される。
        """

        PROXY_DIRECT = 1, "代理・直接"
        PROXY_MAIL = 2, "代理・郵便"

    election = models.ForeignKey(
        Election, verbose_name="選挙名", on_delete=models.CASCADE
    )
    voter = models.ForeignKey(
        User,
        verbose_name="選挙人氏名",
        on_delete=models.CASCADE,
        related_name="voter",
    )
    vote_ward = models.ForeignKey(Ward, verbose_name="病棟", on_delete=models.CASCADE)
    vote_city_sector = models.ForeignKey(
        CitySector, verbose_name="投票区", on_delete=models.CASCADE
    )
    remark = models.CharField(
        verbose_name="備考", max_length=255, null=True, blank=True
    )
    billing_method = models.IntegerField(
        verbose_name="投票用紙請求の方法",
        choices=BillingMethod,
        null=True,
        blank=True,
    )
    proxy_billing_request_date = models.DateField(
        verbose_name="代理請求の依頼を受けた日", null=True, blank=True
    )
    proxy_billing_date = models.DateField(
        verbose_name="代理請求日", null=True, blank=True
    )
    ballot_received_date = models.DateField(
        verbose_name="投票用紙受領日", null=True, blank=True
    )
    vote_date = models.DateField(verbose_name="投票日", null=True, blank=True)
    vote_place = models.ForeignKey(
        VotePlace,
        verbose_name="投票場所",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    vote_observer = models.ForeignKey(
        User,
        verbose_name="投票立会人",
        on_delete=models.CASCADE,
        related_name="voter_witness",
        null=True,
        blank=True,
    )
    applied_for_proxy_voting = models.BooleanField(
        verbose_name="代理投票申請の有無",
        default=False,
    )
    delivery_date = models.DateField(
        verbose_name="投票用紙送付日", null=True, blank=True
    )
    created_at = models.DateTimeField(verbose_name="取込日", auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return f"{self.election.name}, {self.voter}（病棟: {self.vote_ward.name}）"
