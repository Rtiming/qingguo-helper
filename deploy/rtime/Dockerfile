FROM registry-1.docker.io/techxuexi/techxuexi-amd64:dev89@sha256:9d80ec1aaa12a2efabb17466437dd47b2979835e37d654110d8c644c26b00034

COPY requirements.txt /tmp/techxuexi-requirements.txt
# 上游未约束这两个间接依赖，较新的版本与当前Flask接口不兼容。
RUN python -m pip install --no-cache-dir --disable-pip-version-check \
    -r /tmp/techxuexi-requirements.txt \
    Werkzeug==2.1.2 SQLAlchemy==1.4.46 Pillow==9.5.0

# 当前网站已无法由基础镜像的Chrome92稳定渲染，浏览器与驱动固定为同一版本。
RUN wget -q -O /tmp/chrome.zip https://storage.googleapis.com/chrome-for-testing-public/158.0.8127.88/linux64/chrome-linux64.zip \
    && wget -q -O /tmp/chromedriver.zip https://storage.googleapis.com/chrome-for-testing-public/158.0.8127.88/linux64/chromedriver-linux64.zip \
    && unzip -q /tmp/chrome.zip -d /opt \
    && unzip -q /tmp/chromedriver.zip -d /opt \
    && rm -f /opt/google/chrome/chrome /xuexi/chromedriver \
    && ln -s /opt/chrome-linux64/chrome /opt/google/chrome/chrome \
    && ln -s /opt/chromedriver-linux64/chromedriver /xuexi/chromedriver \
    && /opt/google/chrome/chrome --version \
    && /xuexi/chromedriver --version \
    && rm -f /tmp/chrome.zip /tmp/chromedriver.zip

COPY SourcePackages/ /xuexi/
COPY deploy/rtime/serve.py /xuexi/serve.py
WORKDIR /xuexi
ARG TECHXUEXI_VERSION=0.1.0
LABEL org.opencontainers.image.revision="${TECHXUEXI_VERSION}"
ENV TECHXUEXI_VERSION=${TECHXUEXI_VERSION}
ENV TZ=Asia/Shanghai PYTHONUNBUFFERED=1 Nohead=True Pushmode=6 islooplogin=False

ENTRYPOINT ["python", "/xuexi/serve.py"]
