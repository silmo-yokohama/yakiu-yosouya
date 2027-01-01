# 設計: ARC-services
import ssl

from yakiu.store.connect import AUTHORITIES


def test_つなぐ先を確かめる認証局の一覧に_AWS_のものがある() -> None:
    context = ssl.create_default_context(cafile=str(AUTHORITIES))
    subjects = str([cert["subject"] for cert in context.get_ca_certs()])
    assert "'Amazon Root CA 1'" in subjects
