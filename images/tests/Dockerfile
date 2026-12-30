# Local test server, close to the hosting (PHP 8.5, Apache, .htaccess). Never deployed.
FROM php:8.5-apache
RUN apt-get update && apt-get install -y --no-install-recommends libjpeg-dev libpng-dev libwebp-dev libzip-dev \
 && docker-php-ext-configure gd --with-jpeg --with-webp && docker-php-ext-install -j4 gd pdo_mysql exif zip \
 && a2enmod rewrite headers expires && rm -rf /var/lib/apt/lists/*
RUN printf 'upload_max_filesize=50M\npost_max_size=50M\nmemory_limit=128M\ndate.timezone=Europe/Berlin\n' > /usr/local/etc/php/conf.d/hosting.ini \
 && printf '<Directory /var/www/html>\nAllowOverride All\nRequire all granted\n</Directory>\n' > /etc/apache2/conf-enabled/override.conf \
 && mkdir /testdata && chown www-data /testdata
