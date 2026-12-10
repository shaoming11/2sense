# FoundationPose (known-mesh 6D object pose) on top of the authors' own image.
# The image has the Python environment (conda env "my": Python 3.8, torch 2.0 cu118,
# nvdiffrast, pytorch3d, kaolin). This adds the code at a pinned commit and builds the
# one C++ extension the model-based path needs (mycpp).
# Licence: NVIDIA Source Code License, non-commercial ("research or evaluation purposes only").
FROM wenbowen123/foundationpose:latest
ARG FOUNDATIONPOSE_COMMIT=a1b694b
ENV PATH=/opt/conda/envs/my/bin:$PATH
RUN git clone https://github.com/NVlabs/FoundationPose.git /opt/FoundationPose \
 && cd /opt/FoundationPose && git checkout ${FOUNDATIONPOSE_COMMIT} \
 && cd mycpp && mkdir -p build && cd build \
 && cmake .. -DPYTHON_EXECUTABLE=$(which python) && make -j8
WORKDIR /opt/FoundationPose
