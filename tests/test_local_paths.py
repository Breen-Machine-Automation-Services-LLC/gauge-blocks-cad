import pytest

from programs import privacy


@pytest.mark.parametrize('prefix', ['/home/', '/tmp/', '/run/media/', '/var/tmp/', ':\\users\\'])
@pytest.mark.parametrize('encoding', ['ascii', 'utf-16-le'])
def test_local_path_prefixes(tmp_path, prefix, encoding):
    data = ('prefix ' + prefix.upper() + 'synthetic').encode(encoding)
    assert (prefix, encoding) in privacy.scan_local_paths(data)
    drawing = tmp_path / 'drawing.dwg'
    drawing.write_bytes(data)
    with pytest.raises(privacy.PrivacyError) as exc:
        privacy.assert_clean(drawing)
    assert prefix in str(exc.value)
    assert encoding in str(exc.value)


def test_fixed_transfer_path_and_bare_image_are_allowed():
    text = 'Z:\\native-authoring\\J_img.png J_img.png'
    for encoding in ('ascii', 'utf-16-le'):
        assert privacy.scan_local_paths(text.encode(encoding)) == []


@pytest.mark.parametrize('encoding', ['ascii', 'utf-16-le'])
def test_authoring_vm_profile(encoding):
    allowed = 'd:\\UsErS\\bMaS\\x.pc3'.encode(encoding)
    other = 'C:\\Users\\someone\\x.pc3'.encode(encoding)
    lookalike = 'C:\\Users\\BMASX\\'.encode(encoding)
    hit = (':\\users\\', encoding)
    assert privacy.scan_local_paths(allowed) == []
    assert hit in privacy.scan_local_paths(other)
    assert hit in privacy.scan_local_paths(allowed + b' ' + other)
    assert hit in privacy.scan_local_paths(lookalike)
