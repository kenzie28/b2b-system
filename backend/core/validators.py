from django.core.validators import RegexValidator


def numeric_id(length):
    return RegexValidator(
        rf'^\d{{{length}}}$',
        f'Harus tepat {length} digit angka.',
        code='invalid_numeric_id',
    )


def alnum_id(length):
    return RegexValidator(
        rf'^[A-Z0-9]{{{length}}}$',
        f'Harus tepat {length} karakter huruf besar atau angka.',
        code='invalid_alnum_id',
    )


npwp_validator = RegexValidator(
    r'^\d{15,16}$',
    'NPWP harus 15 atau 16 digit angka.',
    code='invalid_npwp',
)
