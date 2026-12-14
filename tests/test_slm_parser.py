import io
import pytest
from engine.slm_parser import SLMParser


def parse(body):
    return SLMParser(io.BytesIO(body.encode())).parse()


def system(body):
    return '<SLM:system xmlns:SLM="SLM">' + body + '</SLM:system>'


def component(body, name='a'):
    return f'<SLM:component name="{name}">{body}</SLM:component>'


COMMAND = '<SLM:command>/bin/demo</SLM:command>'


def test_valid_components():
    result = parse(system(component(COMMAND + '<SLM:repair backoff="2">restart</SLM:repair>') +
                          component(COMMAND + '<SLM:depend state="stateless">a</SLM:depend>', 'b')))
    assert result['a']['backoff'] == '2'
    assert result['b']['dependencies'] == [{'target': 'a', 'state': 'stateless'}]


def test_unspecified_dependency_preserved():
    result = parse(system(component(COMMAND + '<SLM:depend>b</SLM:depend>')))
    assert result['a']['dependencies'][0]['state'] == 'unspecified'


@pytest.mark.parametrize('xml', [
    '<invalid/>',
    '<SLM:system xmlns:SLM="SLM">',
    system(''),
    system(component(COMMAND) + component(COMMAND)),
    system(component('')),
    system(component('<SLM:command> </SLM:command>')),
    system(component(COMMAND + COMMAND)),
    system(component(COMMAND + '<SLM:depend state="typo">b</SLM:depend>')),
    system(component(COMMAND + '<SLM:depend>b</SLM:depend><SLM:depend>b</SLM:depend>')),
    system(component(COMMAND + '<SLM:repair>typo</SLM:repair>')),
    system(component(COMMAND + '<SLM:repair backoff="-1">restart</SLM:repair>')),
    system(component('<SLM:command launch="critical">/bin/demo</SLM:command>')),
    system(component(COMMAND + '<SLM:waitfor wait="delay">10</SLM:waitfor>')),
    system(component(COMMAND) + '<SLM:module name="m"/>'),
    '<!DOCTYPE SLM:system [<!ENTITY x "test">]>' + system(component(COMMAND)),
])
def test_rejected_configuration(xml):
    with pytest.raises(ValueError):
        parse(xml)


def test_utf16_doctype_rejected():
    xml = '<!DOCTYPE SLM:system>' + system(component(COMMAND))
    with pytest.raises(ValueError, match='DOCTYPE'):
        SLMParser(io.BytesIO(xml.encode('utf-16'))).parse()


def test_size_limit():
    with pytest.raises(ValueError, match='2 MiB'):
        SLMParser(io.BytesIO(b' ' * (SLMParser.MAX_BYTES + 1))).parse()
