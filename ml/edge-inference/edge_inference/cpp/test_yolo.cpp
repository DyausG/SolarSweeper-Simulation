#include <iostream>
#include <vector>
#include <array>
#include <algorithm>

#include <opencv2/opencv.hpp>
#include "onnxruntime_cxx_api.h"


int main()
{
    std::cout << "C++ YOLO INT8 inference test starting..."
              << std::endl;


    // --------------------------------
    // 1. Open video
    // --------------------------------

    cv::VideoCapture cap("../../Debris.mp4");

    if (!cap.isOpened())
    {
        std::cerr << "ERROR: Could not open Debris.mp4"
                  << std::endl;

        return 1;
    }

    cv::Mat frame;

    if (!cap.read(frame))
    {
        std::cerr << "ERROR: Could not read a frame"
                  << std::endl;

        return 1;
    }

    std::cout << "Frame captured successfully!"
              << std::endl;

    std::cout << "Original frame size: "
              << frame.cols
              << " x "
              << frame.rows
              << std::endl;


    // --------------------------------
    // 2. Resize to YOLO input
    // --------------------------------

    cv::Mat resized;

    cv::resize(
        frame,
        resized,
        cv::Size(640, 640)
    );

    cv::cvtColor(
        resized,
        resized,
        cv::COLOR_BGR2RGB
    );

    resized.convertTo(
        resized,
        CV_32FC3,
        1.0 / 255.0
    );

    std::cout << "Frame resized and normalized!"
              << std::endl;


    // --------------------------------
    // 3. Convert HWC -> CHW
    // --------------------------------

    std::vector<float> input_tensor_values(
        1 * 3 * 640 * 640
    );

    for (int c = 0; c < 3; c++)
    {
        for (int y = 0; y < 640; y++)
        {
            for (int x = 0; x < 640; x++)
            {
                float pixel =
                    resized.at<cv::Vec3f>(y, x)[c];

                int index =
                    c * 640 * 640
                    + y * 640
                    + x;

                input_tensor_values[index] = pixel;
            }
        }
    }

    std::cout << "YOLO input tensor created!"
              << std::endl;


    // --------------------------------
    // 4. Create ONNX Runtime
    // --------------------------------

    Ort::Env env(
        ORT_LOGGING_LEVEL_WARNING,
        "YOLO"
    );

    Ort::SessionOptions session_options;

    session_options.SetIntraOpNumThreads(1);


    // Windows needs a wide-character path
    Ort::Session session(
        env,
        L"../models/best_nano_int8.onnx",
        session_options
    );

    std::cout << "YOLO INT8 model loaded successfully!"
              << std::endl;


    // --------------------------------
    // 5. Create input tensor
    // --------------------------------

    std::array<int64_t, 4> input_shape =
    {
        1,
        3,
        640,
        640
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
    // 6. Run YOLO inference
    // --------------------------------

    const char* input_name = "images";
    const char* output_name = "output0";

    auto output_tensors =
        session.Run(
            Ort::RunOptions{nullptr},
            &input_name,
            &input_tensor,
            1,
            &output_name,
            1
        );


    // --------------------------------
    // 7. Get output
    // --------------------------------

    float* output =
        output_tensors[0].GetTensorMutableData<float>();

    auto output_info =
        output_tensors[0].GetTensorTypeAndShapeInfo();

    std::vector<int64_t> output_shape =
        output_info.GetShape();

    std::cout << std::endl;

    std::cout << "YOLO output shape: ";

    for (auto dimension : output_shape)
    {
        std::cout << dimension << " ";
    }

    std::cout << std::endl;


    // --------------------------------
    // 8. Parse YOLO output
    // --------------------------------

    // Expected shape:
    //
    // [1, 6, 8400]
    //
    // 6 values per prediction:
    //
    // x, y, width, height,
    // class score(s)

    const int num_predictions = 8400;
    const int num_values = 6;

    const float CONF_THRESHOLD = 0.20f;

    std::vector<cv::Rect> boxes;
    std::vector<float> confidences;
    std::vector<int> class_ids;


    for (int i = 0; i < num_predictions; i++)
    {
        float x =
            output[0 * num_predictions + i];

        float y =
            output[1 * num_predictions + i];

        float w =
            output[2 * num_predictions + i];

        float h =
            output[3 * num_predictions + i];

        float class_score =
            output[4 * num_predictions + i];

        float confidence =
            output[5 * num_predictions + i];

        // This model has one class.
        int class_id = 0;

        if (confidence >= CONF_THRESHOLD)
        {
            int x1 =
                static_cast<int>(x - w / 2.0f);

            int y1 =
                static_cast<int>(y - h / 2.0f);

            int width =
                static_cast<int>(w);

            int height =
                static_cast<int>(h);

            boxes.emplace_back(
                x1,
                y1,
                width,
                height
            );

            confidences.push_back(
                confidence
            );

            class_ids.push_back(
                class_id
            );
        }
    }


    std::cout << "Raw detections above threshold: "
              << boxes.size()
              << std::endl;


    // --------------------------------
    // 9. Non-Maximum Suppression
    // --------------------------------

    std::vector<int> indices;

    cv::dnn::NMSBoxes(
        boxes,
        confidences,
        CONF_THRESHOLD,
        0.45f,
        indices
    );


    std::cout << "Detections after NMS: "
              << indices.size()
              << std::endl;


    // --------------------------------
    // 10. Print detections
    // --------------------------------

    for (int index : indices)
    {
        const cv::Rect& box =
            boxes[index];

        std::cout
            << "Detection: "
            << "class=" << class_ids[index]
            << ", confidence=" << confidences[index]
            << ", box=["
            << box.x << ", "
            << box.y << ", "
            << box.width << ", "
            << box.height
            << "]"
            << std::endl;
    }


    // --------------------------------
    // 11. Finish
    // --------------------------------

    cap.release();

    std::cout << std::endl;

    std::cout
        << "YOLO C++ inference completed successfully!"
        << std::endl;

    return 0;
}