from django.db import migrations


PRODUCT_PHOTOS = {
    'coffee-beans': {
        'description': 'Raw green coffee beans, ready for sorting and delivery.',
        'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/2/22/Aceh%27s_organic_coffee_beans_%284874404035%29.jpg/1280px-Aceh%27s_organic_coffee_beans_%284874404035%29.jpg',
    },
    'dried-coffee-with-husks': {
        'description': 'Whole coffee cherries picked from the garden and spread in the sun to dry with their husks on.',
        'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/3/31/Coffee-cherries-green-coffee-tarrazu-costa-rica.jpg/1280px-Coffee-cherries-green-coffee-tarrazu-costa-rica.jpg',
    },
    'ripe-coffee-cherries': {
        'description': 'Ripe and ripening coffee cherries growing on the tree, ready to be picked.',
        'image_url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e3/Coffee_cherries_of_varying_ripeness%2C_on_a_tree_in_Colombia_%28by_Brian_Smith%29.jpg/1280px-Coffee_cherries_of_varying_ripeness%2C_on_a_tree_in_Colombia_%28by_Brian_Smith%29.jpg',
    },
}


def update_coffee_product_photos(apps, schema_editor):
    CoffeeProduct = apps.get_model('accounts', 'CoffeeProduct')
    for slug, photo in PRODUCT_PHOTOS.items():
        CoffeeProduct.objects.filter(slug=slug).update(
            **photo,
            image_credit='',
            image_credit_url='',
        )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0006_coffeedelivery_transport_fee_ugx_and_more'),
    ]

    operations = [
        migrations.RunPython(update_coffee_product_photos, migrations.RunPython.noop),
    ]
