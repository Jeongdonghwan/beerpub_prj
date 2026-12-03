"""가맹문의 접수 알림 — 인터페이스 분리.

.env 에 ALIGO_KEY / ALIGO_USER_ID / ALIGO_SENDER 가 모두 있으면 알리고 문자,
하나라도 없으면 콘솔 로그만 남긴다. 문구는 config/brand.py 의 "sms".

테스트(과금·실발송 없음):  python -m app.utils.notify 01012345678
"""
import json
import logging
import os
import re
import threading
import urllib.parse
import urllib.request

from config.brand import BRAND

logger = logging.getLogger("beerpub.notify")
logging.basicConfig(level=logging.INFO)

ALIGO_URL = "https://apis.aligo.in/send/"


class Notifier:
    def send(self, inquiry):
        raise NotImplementedError


class ConsoleNotifier(Notifier):
    """개발용 — 콘솔(로그)로만 출력."""

    def send(self, inquiry):
        logger.info(
            "[가맹문의 접수] #%s %s / %s / %s / %s",
            inquiry.id, inquiry.name, inquiry.phone, inquiry.region, inquiry.channel,
        )


def aligo_send(receiver, msg, testmode=False):
    """알리고 문자 1건 발송. 성공 여부(bool) 반환 — 예외는 밖으로 내지 않는다."""
    data = {
        "key": os.environ["ALIGO_KEY"],
        "user_id": os.environ["ALIGO_USER_ID"],
        "sender": re.sub(r"\D", "", os.environ["ALIGO_SENDER"]),
        "receiver": re.sub(r"\D", "", receiver),
        "msg": msg,  # 90바이트 넘으면 알리고가 장문(LMS)으로 자동 전환
    }
    if testmode:
        data["testmode_yn"] = "Y"
    try:
        body = urllib.parse.urlencode(data).encode("utf-8")
        with urllib.request.urlopen(ALIGO_URL, body, timeout=10) as res:
            result = json.loads(res.read().decode("utf-8"))
    except Exception:
        logger.exception("[알리고] 발송 요청 실패 → %s", receiver)
        return False
    ok = str(result.get("result_code")) == "1"
    (logger.info if ok else logger.error)("[알리고] %s → %s", receiver, result)
    return ok


class AligoNotifier(Notifier):
    """문의자에게 접수 안내 문자 + (ALIGO_ADMIN_PHONE 있으면) 담당자에게 접수 알림."""

    def send(self, inquiry):
        fields = {
            "brand": BRAND["name"], "tel": BRAND["phone"],
            "name": inquiry.name, "phone": inquiry.phone,
            "region": inquiry.region or "-", "channel": inquiry.channel or "-",
        }
        jobs = [(inquiry.phone, BRAND["sms"]["customer"].format(**fields))]
        admin = os.environ.get("ALIGO_ADMIN_PHONE", "")
        if admin:
            jobs.append((admin, BRAND["sms"]["admin"].format(**fields)))
        # 문의 접수 응답이 문자 서버를 기다리지 않도록 별도 스레드에서 발송
        threading.Thread(
            target=lambda: [aligo_send(to, msg) for to, msg in jobs], daemon=True
        ).start()


def get_notifier():
    if all(os.environ.get(k) for k in ("ALIGO_KEY", "ALIGO_USER_ID", "ALIGO_SENDER")):
        return AligoNotifier()
    return ConsoleNotifier()


if __name__ == "__main__":
    import sys

    import config.settings  # noqa: F401 — .env 로드

    sample = BRAND["sms"]["customer"].format(
        brand=BRAND["name"], tel=BRAND["phone"], name="홍길동",
        phone=sys.argv[1], region="-", channel="-",
    )
    print(sample, f"({len(sample.encode('cp949'))}바이트)")
    print("성공" if aligo_send(sys.argv[1], sample, testmode=True) else "실패 — 위 로그 확인")
