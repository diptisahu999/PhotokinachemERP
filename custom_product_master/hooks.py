# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Post-init hook executed upon module installation."""
    _logger.info("custom_product_master: Installed successfully. Product master is ready.")
