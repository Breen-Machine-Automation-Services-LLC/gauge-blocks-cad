"""Independent handle allocation for measuring graph construction alternatives."""
import copy


def shifted_handles(document):
    document = copy.deepcopy(document)
    handles = {obj['handle'][2] for obj in document['OBJECTS']}
    def visit(value, key=''):
        if isinstance(value, dict):
            return {k: visit(child, k) for k, child in value.items()}
        if isinstance(value, list):
            if (len(value) == 4 and all(type(v) is int for v in value) and
                    value[2] == value[3] and value[2] in handles and key != 'HANDSEED'):
                target = value[2] + 4096
                return [value[0], (target.bit_length()+7)//8, target, target]
            return [visit(child, key) for child in value]
        return value
    document = visit(document)
    target = max(obj['handle'][2] for obj in document['OBJECTS']) + 20
    document['HEADER']['HANDSEED'] = [0, (target.bit_length()+7)//8, target, target]
    return document
