#include <iostream>
#include <vector>
#include <array>
#include <cmath>

#include <opencv2/opencv.hpp>
#include "onnxruntime_cxx_api.h"

int main()
{
    std::cout << "C++ MobileNet inference test starting..." << std::endl;

    // --------------------------------
    // 1. Open the video
    // --------------------------------

    cv::VideoCapture cap("../../Debris.mp4");

    if (!cap.isOpened())
    {
        std::cerr << "ERROR: Could not open Debris.mp4" << std::endl;
        return 1;
    }

    cv::Mat frame;

    if (!cap.read(frame))
    {
        std::cerr << "ERROR: Could not read a frame" << std::endl;
        return 1;
    }

    std::cout << "Frame captured successfully!" << std::endl;

    std::cout << "Original frame size: "
              << frame.cols << " x " << frame.rows
              << std::endl;


    // --------------------------------
    // 2. Resize to 224 x 224
    // --------------------------------

    cv::Mat resized;

    cv::resize(
        frame,
        resized,
        cv::Size(224, 224)
    );

    // OpenCV uses BGR.
    // MobileNet expects RGB.
    cv::cvtColor(
        resized,
        resized,
        cv::COLOR_BGR2RGB
    );

    // Convert uint8 [0,255] -> float [0,1]
    resized.convertTo(
        resized,
        CV_32FC3,
        1.0 / 255.0
    );

    std::cout << "Frame resized and converted to RGB!" << std::endl;


    // --------------------------------
    // 3. ImageNet normalization
    // --------------------------------

    const float mean[3] =
    {
        0.485f,
        0.456f,
        0.406f
    };

    const float stddev[3] =
    {
        0.229f,
        0.224f,
        0.225f
    };


    // --------------------------------
    // 4. Convert HWC -> CHW
    // --------------------------------

    std::vector<float> input_tensor_values(
        1 * 3 * 224 * 224
    );

    for (int c = 0; c < 3; c++)
    {
        for (int y = 0; y < 224; y++)
        {
            for (int x = 0; x < 224; x++)
            {
                float pixel =
                    resized.at<cv::Vec3f>(y, x)[c];

                // ImageNet normalization
                pixel =
                    (pixel - mean[c]) / stddev[c];

                int index =
                    c * 224 * 224
                    + y * 224
                    + x;

                input_tensor_values[index] = pixel;
            }
        }
    }

    std::cout << "Input tensor created successfully!" << std::endl;


    // --------------------------------
    // 5. Create ONNX Runtime
    // --------------------------------

    Ort::Env env(
        ORT_LOGGING_LEVEL_WARNING,
        "MobileNet"
    );

    Ort::SessionOptions session_options;

    session_options.SetIntraOpNumThreads(1);


    // Windows uses a wide-character path.
    Ort::Session session(
        env,
        L"../models/mobilenet_binary_int8.onnx",
        session_options
    );

    std::cout
        << "MobileNet INT8 model loaded successfully!"
        << std::endl;


    // --------------------------------
    // 6. Create ONNX input tensor
    // --------------------------------

    std::array<int64_t, 4> input_shape =
    {
        1,
        3,
        224,
        224
    };

    Ort::MemoryInfo memory_info =
        Ort::MemoryInfo::CreateCpu(
            OrtArenaAllocator,
            OrtMemTypeDefault
        );

    Ort::Value input_tensor =
        Ort::Value::CreateTensor<float>(
            memory_info,
            input_tensor_values.data(),
            input_tensor_values.size(),
            input_shape.data(),
            input_shape.size()
        );


    // --------------------------------
    // 7. Run MobileNet inference
    // --------------------------------

    const char* input_name = "input";
    const char* output_name = "logits";

    auto output_tensors =
        session.Run(
            Ort::RunOptions{nullptr},
            &input_name,
            &input_tensor,
            1,
            &output_name,
            1
        );

    float* output =
        output_tensors[0].GetTensorMutableData<float>();


    // --------------------------------
    // 8. Print raw model output
    // --------------------------------

    std::cout << std::endl;

    std::cout << "Raw model output:" << std::endl;

    std::cout << "Class 0: "
              << output[0]
              << std::endl;

    std::cout << "Class 1: "
              << output[1]
              << std::endl;


    // --------------------------------
    // 9. Calculate softmax probabilities
    // --------------------------------

    float exp0 = std::exp(output[0]);
    float exp1 = std::exp(output[1]);

    float sum = exp0 + exp1;

    float probability_0 =
        exp0 / sum;

    float probability_1 =
        exp1 / sum;

    std::cout << std::endl;

    std::cout << "Probability class 0: "
              << probability_0
              << std::endl;

    std::cout << "Probability class 1: "
              << probability_1
              << std::endl;


    // --------------------------------
    // 10. Determine prediction
    // --------------------------------

    int prediction =
        (probability_1 > probability_0)
        ? 1
        : 0;

    std::cout << std::endl;

    std::cout << "Prediction: "
              << prediction
              << std::endl;


    // --------------------------------
    // 11. Finish
    // --------------------------------

    cap.release();

    std::cout << std::endl;

    std::cout
        << "MobileNet C++ inference completed successfully!"
        << std::endl;

    return 0;
}