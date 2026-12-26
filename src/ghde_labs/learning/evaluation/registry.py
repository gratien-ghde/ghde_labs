"""Only trusted, installed evaluator adapters can be selected by a manifest."""
from .evaluators.juice_shop import JuiceShopEvaluator
from .evaluators.manual import ManualRubricEvaluator
from .evaluators.juice_shop_coding import JuiceShopCodingEvaluator
from ...validation import ValidationError

EVALUATORS = {'juice_shop':JuiceShopEvaluator(),'manual_rubric':ManualRubricEvaluator(), 'juice_shop_coding':JuiceShopCodingEvaluator()}


def adapter(name):
    if not isinstance(name,str) or name not in EVALUATORS:
        raise ValidationError('Unknown or not implemented evaluator')
    return EVALUATORS[name]
