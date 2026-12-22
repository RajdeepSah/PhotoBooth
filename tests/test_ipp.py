import pytest

from booth.printing import ipp


def test_requests_are_laid_out_as_the_standard_says():
    body = ipp.encode(ipp.GET_JOB_ATTRIBUTES, [
        (ipp.CHARSET, "attributes-charset", "utf-8"),
        (ipp.INTEGER, "job-id", 7),
        (ipp.KEYWORD, "requested-attributes", ["a", "bc"]),
    ], request_id=9)
    assert body == (
        b"\x02\x00\x00\x09\x00\x00\x00\x09" b"\x01"
        b"\x47\x00\x12attributes-charset\x00\x05utf-8"
        b"\x21\x00\x06job-id\x00\x04\x00\x00\x00\x07"
        b"\x44\x00\x14requested-attributes\x00\x01a"
        b"\x44\x00\x00\x00\x02bc"
        b"\x03")


def test_replies_with_several_jobs_are_kept_apart():
    reply = (b"\x02\x00\x00\x00\x00\x00\x00\x01" b"\x01\x47\x00\x12attributes-charset\x00\x05utf-8"
             b"\x02\x21\x00\x06job-id\x00\x04\x00\x00\x00\x01\x42\x00\x08job-name\x00\x01a"
             b"\x02\x21\x00\x06job-id\x00\x04\x00\x00\x00\x02\x42\x00\x08job-name\x00\x01b" b"\x03")
    assert [job["job-name"] for job in ipp.decode(reply).jobs] == [["a"], ["b"]]


@pytest.mark.parametrize("reply", [b"", b"\x02\x00", b"\x02\x00\x00\x00\x00\x00\x00\x01\x01\x47\x00\x12attr"])
def test_a_cut_off_reply_is_an_error_not_a_crash(reply):
    with pytest.raises(ipp.IppError, match="incomplete"):
        ipp.decode(reply)
