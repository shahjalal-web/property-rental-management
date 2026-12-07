from odoo import fields, models


class RentalPropertyTag(models.Model):
    _name = 'rental.property.tag'
    _description = 'Property Amenity'
    _order = 'name'

    name = fields.Char(required=True, translate=True)
    color = fields.Integer()

    _name_unique = models.Constraint(
        'UNIQUE(name)',
        'This amenity already exists.',
    )
